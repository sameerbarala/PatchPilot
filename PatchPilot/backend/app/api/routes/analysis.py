"""Analysis routes: start run, status, SSE event stream, agent details."""
import asyncio
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List
from app.database.session import get_db
from app.models.models import (
    AnalysisRun,
    ApplicationSettings,
    Repository,
    AgentExecution,
    Patch,
    TestReport,
    TokenUsage
)
from app.schemas.schemas import (
    AnalysisRunCreate,
    AnalysisRunResponse,
    AgentExecutionResponse,
    PatchResponse,
    TestReportResponse,
    TokenUsageSummary
)
from app.services.event_manager import event_manager
from app.services.workflow_service import workflow_service
from app.integrations.github import GitHubClient
from app.core.config import settings
from app.integrations.llm import LLMClient
from app.integrations.docker import DockerSandbox

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.post("/start", response_model=AnalysisRunResponse)
def start_analysis(
    req: AnalysisRunCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    gh = GitHubClient()
    repo_full_name, issue_num = gh.parse_issue_url(req.issue_url)
    if not repo_full_name or not issue_num:
        raise HTTPException(status_code=422, detail="Enter a GitHub issue URL in the form https://github.com/owner/repository/issues/123.")
    if not gh.is_configured():
        raise HTTPException(status_code=503, detail="GitHub is not configured. Set GITHUB_TOKEN in backend/.env.")
    if not LLMClient().is_configured():
        raise HTTPException(status_code=503, detail="Gemini is not configured. Set GEMINI_API_KEY in backend/.env.")
    if not DockerSandbox().is_available():
        raise HTTPException(status_code=503, detail="Docker is unavailable. Start Docker and build the patchpilot-sandbox image before starting an analysis.")
    if req.repository_id:
        selected = db.query(Repository).filter(Repository.id == req.repository_id).first()
        if not selected or selected.full_name.lower() != repo_full_name.lower():
            raise HTTPException(status_code=422, detail="Selected repository does not match the repository in the issue URL.")
    try:
        remote_repo = gh._gh.get_repo(repo_full_name)
        if (remote_repo.language or "").lower() != "python":
            raise HTTPException(status_code=422, detail="PatchPilot currently supports Python repositories only.")
        details = gh.get_issue_details(repo_full_name, issue_num)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not details.get("title"):
        raise HTTPException(status_code=422, detail="The GitHub issue has no title.")
    title = details["title"]
    body = details.get("body") or ""

    # Ensure repository exists in DB
    repo_id = req.repository_id
    if not repo_id and repo_full_name:
        repo = db.query(Repository).filter(Repository.full_name == repo_full_name).first()
        if not repo:
            repo = Repository(
                github_url=f"https://github.com/{repo_full_name}",
                full_name=repo_full_name,
                name=repo_full_name.split("/")[-1],
                default_branch="main",
                language="Python"
            )
            db.add(repo)
            db.commit()
            db.refresh(repo)
        repo_id = repo.id

    app_config = db.query(ApplicationSettings).first()
    attempt_limit = min(app_config.max_attempts, 3) if app_config else min(settings.MAX_ATTEMPTS, 3)
    run = AnalysisRun(
        issue_url=req.issue_url,
        issue_number=issue_num or 1,
        issue_title=title,
        issue_body=body,
        repository_id=repo_id,
        status="pending",
        current_attempt=0,
        max_attempts=attempt_limit
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Launch asynchronous background task
    background_tasks.add_task(workflow_service.start_run_async, run.id)

    return run


@router.get("/{run_id}/status", response_model=AnalysisRunResponse)
def get_run_status(run_id: str, db: Session = Depends(get_db)):
    run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Analysis run not found")
    return run


@router.get("/{run_id}/events")
async def stream_run_events(run_id: str):
    """Server-Sent Events endpoint for real-time agent updates."""
    queue = await event_manager.subscribe(run_id)

    async def event_generator():
        try:
            while True:
                data = await queue.get()
                yield f"data: {data}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            await event_manager.unsubscribe(run_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.get("/{run_id}/agents", response_model=List[AgentExecutionResponse])
def get_run_agents(run_id: str, db: Session = Depends(get_db)):
    agents = db.query(AgentExecution).filter(AgentExecution.run_id == run_id).all()
    return agents


@router.get("/{run_id}/patch", response_model=PatchResponse)
def get_latest_patch(run_id: str, db: Session = Depends(get_db)):
    patch = (
        db.query(Patch)
        .filter(Patch.run_id == run_id)
        .order_by(Patch.attempt_number.desc())
        .first()
    )
    if not patch:
        raise HTTPException(status_code=404, detail="No patch found for this run")
    return patch


@router.get("/{run_id}/tests", response_model=TestReportResponse)
def get_latest_tests(run_id: str, db: Session = Depends(get_db)):
    test_rep = (
        db.query(TestReport)
        .filter(TestReport.run_id == run_id)
        .order_by(TestReport.attempt_number.desc())
        .first()
    )
    if not test_rep:
        raise HTTPException(status_code=404, detail="No test report found for this run")
    return test_rep


@router.get("/{run_id}/tokens", response_model=TokenUsageSummary)
def get_run_tokens(run_id: str, db: Session = Depends(get_db)):
    usages = db.query(TokenUsage).filter(TokenUsage.run_id == run_id).all()
    total_prompt = sum(u.prompt_tokens for u in usages)
    total_comp = sum(u.completion_tokens for u in usages)
    total_tok = sum(u.total_tokens for u in usages)
    app_config = db.query(ApplicationSettings).first()

    by_agent = {}
    for u in usages:
        if u.agent_type not in by_agent:
            by_agent[u.agent_type] = {"prompt": 0, "completion": 0, "total": 0, "calls": 0}
        by_agent[u.agent_type]["prompt"] += u.prompt_tokens
        by_agent[u.agent_type]["completion"] += u.completion_tokens
        by_agent[u.agent_type]["total"] += u.total_tokens
        by_agent[u.agent_type]["calls"] += u.llm_calls

    return TokenUsageSummary(
        prompt_tokens=total_prompt,
        completion_tokens=total_comp,
        total_tokens=total_tok,
        total_calls=sum(u.llm_calls for u in usages),
        token_budget=app_config.token_budget if app_config else settings.TOKEN_BUDGET,
        usage_available=bool(usages) and any(u.total_tokens > 0 for u in usages),
        by_agent=by_agent
    )


@router.get("/{run_id}/diff")
def get_run_diff(run_id: str, db: Session = Depends(get_db)):
    patch = (
        db.query(Patch)
        .filter(Patch.run_id == run_id)
        .order_by(Patch.attempt_number.desc())
        .first()
    )
    if not patch:
        return {"diff": ""}
    return {"diff": patch.diff_content}
