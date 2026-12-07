"""Workflow execution service: starts LangGraph workflow in background."""
import os
import asyncio
from datetime import datetime
from typing import Optional
from app.integrations.github import GitHubClient
from app.graph.workflow import patchpilot_workflow
from app.graph.state import PatchPilotState
from app.database.session import SessionLocal
from app.models.models import AnalysisRun, Repository, ApplicationSettings
from app.core.config import settings
from app.models.models import AgentExecution
from app.schemas.schemas import AgentEvent
from app.services.event_manager import event_manager
from app.services.repository_profile import detect_repository_profile


class WorkflowService:
    """Manages asynchronous lifecycle of analysis runs."""

    @staticmethod
    def recover_interrupted_runs():
        """Reconcile work lost when the draft's single API worker exits."""
        stages = {
            "pending": "system", "running": "system", "cloning": "system",
            "planning": "planner", "coding": "coder", "testing": "tester",
            "reviewing": "reviewer",
            "publishing": "system",
        }
        with SessionLocal() as db:
            for run in db.query(AnalysisRun).filter(AnalysisRun.status.in_(list(stages))):
                stage = run.status
                message = f"The backend restarted during {stage}. Use Retry to start a fresh analysis."
                if stage == "publishing":
                    message = (
                        run.error_message
                        if (run.error_message or "").startswith("Failed to create GitHub pull request")
                        else "Failed to create GitHub pull request: the backend restarted during publishing. Use Retry PR creation to reuse the tested patch."
                    )
                run.status = "failed"
                run.final_verdict = "failed"
                run.error_message = message
                run.completed_at = datetime.utcnow()
                db.add(AgentExecution(
                    run_id=run.id,
                    agent_type=stages[stage],
                    attempt_number=max(run.current_attempt or 0, 1),
                    status="failed",
                    output_summary=message,
                    error_message=message,
                    output_data={"stage": stage, "error": message},
                ))
            db.commit()

    @staticmethod
    def _redact_error(message: str) -> str:
        """Remove configured credentials before errors are persisted or broadcast."""
        for secret in (settings.GITHUB_TOKEN, settings.GEMINI_API_KEY):
            if secret:
                message = message.replace(secret, "[redacted]")
        return message[:4000]

    @staticmethod
    async def start_run_async(run_id: str):
        """Asynchronous execution task for LangGraph workflow."""
        db = SessionLocal()
        run = None
        try:
            run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
            if not run:
                return

            gh = GitHubClient()
            repo_name = None
            if run.repository_id:
                repo = db.query(Repository).filter(Repository.id == run.repository_id).first()
                if repo:
                    repo_name = repo.full_name
            if not repo_name:
                repo_name, _ = gh.parse_issue_url(run.issue_url)
            if not repo_name:
                raise RuntimeError("The run does not reference a valid GitHub repository.")

            # Setup isolated run workspace directory
            base_dir = os.path.abspath(f"./workspaces/run_{run_id}")
            run.status = "cloning"
            db.commit()
            repo_path = gh.clone_repository(repo_name, base_dir)

            repo = db.query(Repository).filter(Repository.full_name == repo_name).first()
            profile = detect_repository_profile(
                repo_path, github_language=repo.language if repo else None
            )
            if not profile.supported:
                raise RuntimeError(profile.limitation or "Repository is unsupported by the configured sandbox.")

            file_tree = (
                "DETECTED REPOSITORY PROFILE (static inspection):\n"
                f"{profile.as_dict()}\n\n"
                "REPOSITORY FILE TREE:\n"
                f"{gh.extract_file_tree(repo_path)}"
            )
            file_summaries = gh.extract_python_summaries(repo_path)

            issue_data = gh.get_issue_details(repo_name, run.issue_number or 1)
            app_config = db.query(ApplicationSettings).first()
            initial_state: PatchPilotState = {
                "run_id": run.id,
                "issue_url": run.issue_url,
                "issue_number": run.issue_number or 1,
                "issue_title": run.issue_title or f"Bug in {repo_name}",
                "issue_body": run.issue_body or "Investigate and apply minimal bug fix.",
                "issue_comments": issue_data.get("comments", []),
                "repo_full_name": repo_name,
                "repo_path": repo_path,
                "file_tree": file_tree,
                "file_summaries": file_summaries,
                "repo_profile": profile.as_dict(),
                "current_attempt": 0,
                "max_attempts": min(app_config.max_attempts if app_config else (run.max_attempts or settings.MAX_ATTEMPTS), 3),
                "total_tokens": 0,
                "token_budget": app_config.token_budget if app_config else settings.TOKEN_BUDGET,
                "llm_model": app_config.llm_model if app_config else settings.LLM_MODEL,
                "prompt_tokens_available": True,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "agent_token_usage": {},
                "execution_timings": {},
                "status": "running"
            }

            run.status = "planning"
            db.commit()

            # Execute LangGraph workflow
            final_state = await patchpilot_workflow.ainvoke(initial_state)

            # Update final status in DB
            run.status = final_state.get("status", "completed")
            run.final_verdict = final_state.get("final_verdict", "approved")
            run.pr_url = final_state.get("pr_url")
            run.pr_number = final_state.get("pr_number")
            db.commit()

        except Exception as e:
            safe_error = WorkflowService._redact_error(str(e))
            if run:
                failed_stage = run.status if run.status in {"planning", "coding", "testing", "reviewing", "cloning", "publishing"} else "system"
                agent_type = {
                    "planning": "planner",
                    "coding": "coder",
                    "testing": "tester",
                    "reviewing": "reviewer",
                }.get(failed_stage, "system")
                run.status = "failed"
                run.final_verdict = "failed"
                run.error_message = f"Stage '{failed_stage}' failed: {safe_error}"
                db.add(AgentExecution(
                    run_id=run.id,
                    agent_type=agent_type,
                    attempt_number=max(run.current_attempt or 0, 1),
                    status="failed",
                    input_summary=f"Workflow stage: {failed_stage}",
                    output_summary=safe_error[:500],
                    output_data={"stage": failed_stage, "error": safe_error},
                    error_message=safe_error,
                ))
                db.commit()
                try:
                    await event_manager.emit(AgentEvent(
                        run_id=run.id,
                        agent_type=agent_type,
                        status="failed",
                        message=f"{failed_stage.capitalize()} failed: {safe_error[:500]}",
                        data={"stage": failed_stage, "error": safe_error},
                    ))
                except Exception:
                    pass
        finally:
            db.close()


workflow_service = WorkflowService()
