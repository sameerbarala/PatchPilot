"""Stateful LangGraph workflow definition and node implementations."""
import os
import asyncio
import json
import time
from typing import Dict, Any
from langgraph.graph import StateGraph, END
from app.graph.state import PatchPilotState
from app.graph.routing import after_planner, after_coder, after_tests, after_review
from app.agents.planner import PlannerAgent
from app.agents.coder import CoderAgent
from app.agents.tester import TesterAgent
from app.agents.reviewer import ReviewerAgent
from app.integrations.llm import LLMClient
from app.integrations.github import GitHubClient
from app.services.event_manager import event_manager
from app.schemas.schemas import AgentEvent
from app.database.session import SessionLocal
from app.models.models import (
    AnalysisRun,
    AgentExecution,
    Patch,
    TestReport,
    PullRequest,
    TokenUsage
)


# Helper to persist agent execution to DB and emit SSE event
def update_run_stage(run_id: str, stage: str):
    db = SessionLocal()
    try:
        run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
        if run:
            run.status = stage
            db.commit()
    finally:
        db.close()


async def record_agent_step(
    run_id: str,
    agent_type: str,
    attempt: int,
    status: str,
    input_summary: str,
    output_summary: str,
    output_data: Any,
    duration_ms: int,
    tokens: Dict[str, int]
):
    # Emit SSE
    await event_manager.emit(AgentEvent(
        run_id=run_id,
        agent_type=agent_type,
        status=status,
        message=f"{agent_type.capitalize()} {status}",
        data={"output": output_summary, "attempt": attempt, "duration_ms": duration_ms}
    ))

    # Persist in DB
    db = SessionLocal()
    try:
        run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
        if run:
            run.status = agent_type if status == "running" else run.status
            run.current_attempt = attempt

        exec_record = AgentExecution(
            run_id=run_id,
            agent_type=agent_type,
            attempt_number=attempt,
            status=status,
            input_summary=input_summary,
            output_summary=output_summary,
            output_data=output_data,
            execution_time_ms=duration_ms
        )
        db.add(exec_record)

        if tokens.get("called", True):
            token_record = TokenUsage(
                run_id=run_id,
                agent_type=agent_type,
                attempt_number=attempt,
                prompt_tokens=tokens.get("prompt_tokens", 0),
                completion_tokens=tokens.get("completion_tokens", 0),
                total_tokens=tokens.get("total_tokens", 0),
                llm_calls=max(1, tokens.get("llm_calls", 1)),
                model_name=tokens.get("model", "unknown")
            )
            db.add(token_record)

        db.commit()
    except Exception as e:
        print(f"[RecordAgentStep] Database write failed ({type(e).__name__}).")
        db.rollback()
    finally:
        db.close()


# Graph Nodes
async def planner_node(state: PatchPilotState) -> Dict[str, Any]:
    run_id = state["run_id"]
    update_run_stage(run_id, "planning")
    await event_manager.emit(AgentEvent(
        run_id=run_id,
        agent_type="planner",
        status="running",
        message="Planner analyzing issue report and localizing bug..."
    ))

    planner = PlannerAgent(LLMClient(model_name=state.get("llm_model")))
    output = await planner.run(
        issue_title=state["issue_title"],
        issue_body=state["issue_body"],
        issue_comments=state.get("issue_comments", []),
        file_tree=state.get("file_tree", ""),
        function_summaries=state.get("file_summaries", {})
    )

    tokens = {
        "prompt_tokens": output.prompt_tokens,
        "completion_tokens": output.completion_tokens,
        "total_tokens": output.total_tokens,
        "llm_calls": output.llm_calls,
        "usage_available": output.usage_available,
        "model": output.model
    }

    await record_agent_step(
        run_id=run_id,
        agent_type="planner",
        attempt=1,
        status="completed",
        input_summary=f"Issue: {state['issue_title']}",
        output_summary=f"Hypothesis: {output.root_cause[:120]}...",
        output_data=output.model_dump(),
        duration_ms=output.execution_time_ms,
        tokens=tokens
    )

    return {
        "planner_output": output.model_dump(),
        "total_tokens": state.get("total_tokens", 0) + output.total_tokens,
        "prompt_tokens": state.get("prompt_tokens", 0) + output.prompt_tokens,
        "completion_tokens": state.get("completion_tokens", 0) + output.completion_tokens,
        "prompt_tokens_available": state.get("prompt_tokens_available", True) and output.usage_available,
        "current_attempt": 1
    }


async def coder_node(state: PatchPilotState) -> Dict[str, Any]:
    run_id = state["run_id"]
    attempt = state.get("current_attempt", 1)
    update_run_stage(run_id, "coding")

    await event_manager.emit(AgentEvent(
        run_id=run_id,
        agent_type="coder",
        status="running",
        message=f"Coder generating unified diff patch (Attempt {attempt}/{state.get('max_attempts', 3)})..."
    ))

    # Read relevant context files
    repo_path = state["repo_path"]
    planner_out = state.get("planner_output") or {}
    req_context = planner_out.get("required_context", ["src/calculator.py"])

    snippets = {}
    for rel_path in req_context:
        full_path = os.path.realpath(os.path.join(repo_path, rel_path))
        repo_root = os.path.realpath(repo_path)
        if (len(snippets) < 8 and full_path.startswith(repo_root + os.sep)
                and rel_path.endswith(".py")
                and os.path.isfile(full_path)):
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    snippets[rel_path] = f.read(20000)
            except Exception:
                pass

    coder = CoderAgent(LLMClient(model_name=state.get("llm_model")))
    plan_text = json.dumps({
        "issue_title": state.get("issue_title", ""),
        "issue_description": (state.get("issue_body") or "")[:12000],
        "root_cause": planner_out.get("root_cause", ""),
        "fix_plan": planner_out.get("fix_plan", []),
    }, indent=2)
    output = await coder.run(
        plan_summary=plan_text,
        relevant_code_snippets=snippets,
        attempt_number=attempt,
        feedback=state.get("feedback"),
        previous_diff=state.get("current_patch"),
        repo_path=repo_path,
        reproduction_test_code=state.get("reproduction_test"),
    )

    tokens = {
        "prompt_tokens": output.prompt_tokens,
        "completion_tokens": output.completion_tokens,
        "total_tokens": output.total_tokens,
        "llm_calls": output.llm_calls,
        "usage_available": output.usage_available,
        "model": output.model
    }

    status_str = "completed" if output.is_valid or output.no_change else "failed"
    await record_agent_step(
        run_id=run_id,
        agent_type="coder",
        attempt=attempt,
        status=status_str,
        input_summary=f"Fix plan + code context ({len(snippets)} files)",
        output_summary=(
            f"No patch proposed: {output.explanation[:140]}" if output.no_change
            else f"Patch rejected before tests: {output.validation_error[:140]}"
            if not output.is_valid and output.validation_error
            else f"Diff generated for {len(output.modified_files)} files: {output.explanation[:100]}"
        ),
        output_data=output.model_dump(),
        duration_ms=output.execution_time_ms,
        tokens=tokens
    )

    # Persist patch record
    db = SessionLocal()
    try:
        p_record = Patch(
            run_id=run_id,
            attempt_number=attempt,
            diff_content=output.diff,
            modified_files=output.modified_files,
            explanation=output.explanation,
            is_valid=output.is_valid,
            validation_errors=output.validation_error
        )
        if not output.no_change:
            db.add(p_record)
        db.commit()
    finally:
        db.close()

    return {
        "current_patch": output.diff,
        "modified_files": output.modified_files,
        "patch_explanation": output.explanation,
        "patch_valid": output.is_valid,
        "no_change_reason": (
            f"{output.explanation[:800]}\nSource in {output.no_change_path}:\n{output.no_change_excerpt[:1200]}"
            if output.no_change else ""
        ),
        "current_attempt": attempt + (1 if not output.is_valid and not output.no_change else 0),
        "feedback": output.validation_error if not output.is_valid else state.get("feedback"),
        "total_tokens": state.get("total_tokens", 0) + output.total_tokens,
        "prompt_tokens": state.get("prompt_tokens", 0) + output.prompt_tokens,
        "completion_tokens": state.get("completion_tokens", 0) + output.completion_tokens
        , "prompt_tokens_available": state.get("prompt_tokens_available", True) and output.usage_available
    }


async def tester_node(state: PatchPilotState) -> Dict[str, Any]:
    run_id = state["run_id"]
    update_run_stage(run_id, "testing")
    attempt = state.get("current_attempt", 1)

    await event_manager.emit(AgentEvent(
        run_id=run_id,
        agent_type="tester",
        status="running",
        message="Tester running pytest suite inside isolated Docker sandbox..."
    ))

    tester = TesterAgent(llm_client=LLMClient(model_name=state.get("llm_model")))
    repro_test = state.get("reproduction_test")
    repro_usage = {}

    # Generate reproduction test once per issue
    repro_generated = state.get("reproduction_test_generated", False)
    if not repro_generated:
        snippets = {}
        planner_out = state.get("planner_output") or {}
        repo_root = os.path.realpath(state["repo_path"])
        for rel_path in planner_out.get("required_context", [])[:5]:
            fpath = os.path.realpath(os.path.join(repo_root, rel_path))
            if fpath.startswith(repo_root + os.sep) and rel_path.endswith(".py") and "test" not in rel_path.lower() and os.path.isfile(fpath):
                with open(fpath, "r", encoding="utf-8") as f:
                    snippets[rel_path] = f.read(12000)

        repro_res = await tester.generate_reproduction_test(
            issue_title=state["issue_title"],
            issue_body=state["issue_body"],
            relevant_code=snippets
        )
        repro_test = repro_res.get("reproduction_test")
        repro_usage = repro_res
        repro_generated = True

    # Run tests in Docker sandbox
    test_out = tester.apply_patch_and_test(
        repo_path=state["repo_path"],
        diff_content=state.get("current_patch", ""),
        reproduction_test_code=repro_test,
        token_usage=repro_usage
    )

    # Persist test report
    db = SessionLocal()
    try:
        report_record = TestReport(
            run_id=run_id,
            attempt_number=attempt,
            docker_status=test_out.docker_status,
            total_tests=test_out.total_tests,
            passed_tests=test_out.passed_tests,
            failed_tests=test_out.failed_tests,
            skipped_tests=test_out.skipped_tests,
            execution_time_ms=test_out.execution_time_ms,
            failure_details={
                "failure_category": test_out.failure_category,
                "candidate": {
                    "exit_code": test_out.exit_code,
                    "command": test_out.test_command,
                    "stdout": test_out.stdout,
                    "stderr": test_out.stderr,
                    "logs_truncated": test_out.logs_truncated,
                    "condensed_logs": test_out.condensed_logs,
                },
                "baseline": test_out.baseline_summary,
                "reproduction_baseline": test_out.reproduction_baseline_summary,
            },
            reproduction_test_status=test_out.reproduction_test_status,
            reproduction_test_code=repro_test,
            condensed_logs=test_out.condensed_logs,
            overall_verdict=test_out.overall_verdict
        )
        db.add(report_record)
        db.commit()
    finally:
        db.close()

    status_str = "completed" if test_out.overall_verdict == "passed" else "failed"
    if test_out.docker_status == "patch_rejected":
        test_summary = "Patch could not be applied; no tests were executed."
    else:
        test_summary = f"Result: {test_out.passed_tests}/{test_out.total_tests} passed. Verdict: {test_out.overall_verdict}"
    await record_agent_step(
        run_id=run_id,
        agent_type="tester",
        attempt=attempt,
        status=status_str,
        input_summary="Candidate diff patch + pytest test suite",
        output_summary=test_summary,
        output_data=test_out.model_dump(),
        duration_ms=test_out.execution_time_ms,
        tokens={"prompt_tokens": test_out.prompt_tokens, "completion_tokens": test_out.completion_tokens, "total_tokens": test_out.total_tokens, "llm_calls": test_out.llm_calls, "usage_available": test_out.usage_available, "model": test_out.model, "called": bool(test_out.model)}
    )

    feedback_msg = None
    if test_out.overall_verdict != "passed":
        feedback_msg = (
            f"Test failure category: {test_out.failure_category}\n"
            f"New failing test IDs: {', '.join(test_out.new_failed_test_names + test_out.new_error_test_names) or 'see report'}\n"
            f"Relevant test diagnostics:\n{test_out.condensed_logs}"
        )

    return {
        "test_report": test_out.model_dump(),
        "reproduction_test": repro_test,
        "reproduction_test_generated": repro_generated,
        "feedback": feedback_msg,
        "total_tokens": state.get("total_tokens", 0) + test_out.total_tokens,
        "prompt_tokens": state.get("prompt_tokens", 0) + test_out.prompt_tokens,
        "completion_tokens": state.get("completion_tokens", 0) + test_out.completion_tokens,
        "prompt_tokens_available": state.get("prompt_tokens_available", True) and (test_out.usage_available if repro_usage else True),
        "current_attempt": attempt + (1 if test_out.overall_verdict != "passed" else 0)
    }


async def reviewer_node(state: PatchPilotState) -> Dict[str, Any]:
    run_id = state["run_id"]
    attempt = state.get("current_attempt", 1)
    update_run_stage(run_id, "reviewing")

    await event_manager.emit(AgentEvent(
        run_id=run_id,
        agent_type="reviewer",
        status="running",
        message="Reviewer performing independent code quality, scope, and safety audit..."
    ))

    reviewer = ReviewerAgent(LLMClient(model_name=state.get("llm_model")))
    planner_out = state.get("planner_output") or {}
    test_rep = state.get("test_report") or {}
    baseline = test_rep.get("baseline_summary", {})
    test_summary_str = (
        f"Candidate verdict: {test_rep.get('overall_verdict')}; "
        f"candidate passed/failed/total: {test_rep.get('passed_tests')}/"
        f"{test_rep.get('failed_tests')}/{test_rep.get('total_tests')}; "
        f"unpatched baseline passed/failed: {baseline.get('passed_tests')}/"
        f"{baseline.get('failed_tests')}; known baseline failures: "
        f"{baseline.get('failed_test_names', [])}; "
        f"new failed test IDs: {test_rep.get('new_failed_test_names', [])}; "
        f"new error test IDs: {test_rep.get('new_error_test_names', [])}; "
        f"reproduction test: {test_rep.get('reproduction_test_status')}; "
        f"failure category: {test_rep.get('failure_category')}"
    )

    output = await reviewer.run(
        issue_title=state["issue_title"],
        issue_body=state["issue_body"],
        fix_plan=planner_out.get("fix_plan", []),
        patch_diff=state.get("current_patch", ""),
        test_summary=test_summary_str,
        original_code_context=test_rep.get("original_code_context", {}),
        modified_code_context=test_rep.get("modified_code_context", {}),
    )

    tokens = {
        "prompt_tokens": output.prompt_tokens,
        "completion_tokens": output.completion_tokens,
        "total_tokens": output.total_tokens,
        "llm_calls": output.llm_calls,
        "usage_available": output.usage_available,
        "model": output.model
    }

    status_str = (
        "completed" if output.verdict == "APPROVE" else
        "needs_revision" if output.verdict == "REVISE" else
        "failed"
    )
    await record_agent_step(
        run_id=run_id,
        agent_type="reviewer",
        attempt=attempt,
        status=status_str,
        input_summary="Candidate unified diff + test execution verdict",
        output_summary=f"Verdict: {output.verdict}. {output.summary[:100]}",
        output_data=output.model_dump(),
        duration_ms=output.execution_time_ms,
        tokens=tokens
    )

    feedback_msg = state.get("feedback")
    if output.verdict == "REVISE":
        issue_texts = [
            f"- [{i.severity}] {i.file}: {i.description} (Suggested correction: {i.suggestion})"
            for i in output.issues if i.blocking
        ]
        feedback_msg = f"Reviewer requested revisions:\n" + "\n".join(issue_texts)
    elif output.verdict == "UNABLE_TO_VERIFY":
        feedback_msg = f"Reviewer could not verify the patch: {output.summary}"

    return {
        "reviewer_verdict": output.verdict,
        "reviewer_summary": output.summary,
        "reviewer_comments": [i.model_dump() for i in output.issues],
        "feedback": feedback_msg,
        "total_tokens": state.get("total_tokens", 0) + output.total_tokens,
        "prompt_tokens": state.get("prompt_tokens", 0) + output.prompt_tokens,
        "completion_tokens": state.get("completion_tokens", 0) + output.completion_tokens,
        "prompt_tokens_available": state.get("prompt_tokens_available", True) and output.usage_available,
        "current_attempt": attempt + (1 if output.verdict != "APPROVE" else 0)
    }


async def open_pr_node(state: PatchPilotState) -> Dict[str, Any]:
    """Opens a pull request on GitHub for human developer review (NEVER merges)."""
    run_id = state["run_id"]
    repo_name = state["repo_full_name"]
    branch_name = f"patchpilot/fix-issue-{state.get('issue_number', 1)}-{run_id[:8]}"

    planner_out = state.get("planner_output") or {}
    test_rep = state.get("test_report") or {}
    review_notes = "".join(
        f"- {finding.get('description', '')[:500]}\n"
        for finding in (state.get("reviewer_comments") or [])
        if not finding.get("blocking") and finding.get("description")
    )
    pr_title = f"Fix: {state['issue_title']} (Automated by PatchPilot)"
    pr_body = (
        f"## 🤖 PatchPilot Automated Bug Fix\n\n"
        f"**Target Issue:** #{state.get('issue_number')}\n\n"
        f"### 📋 Root Cause Diagnosis\n"
        f"{planner_out.get('root_cause', 'N/A')}\n\n"
        f"### 🛠️ Patch Summary\n"
        f"{state.get('patch_explanation', 'Code modifications applied.')}\n\n"
        f"### 🧪 Test Execution\n"
        f"- **Docker Sandbox Status:** {test_rep.get('docker_status', 'success')}\n"
        f"- **Tests Passed:** {test_rep.get('passed_tests', 0)}/{test_rep.get('total_tests', 0)}\n\n"
        f"### 🛡️ Reviewer Audit\n"
        f"- **Verdict:** {state.get('reviewer_verdict', 'APPROVE')}\n\n"
        f"{state.get('reviewer_summary', '')[:1000]}\n\n"
        f"{review_notes}\n"
        f"---\n*A human maintainer must review and merge this pull request. PatchPilot never auto-merges code.*"
    )

    gh = GitHubClient()
    from git import Repo

    update_run_stage(run_id, "publishing")
    verified_base_sha = Repo(state["repo_path"]).head.commit.hexsha
    pr_url, pr_num = await asyncio.to_thread(
        gh.create_branch_and_pr,
        repo_full_name=repo_name,
        branch_name=branch_name,
        commit_message=f"fix: address issue #{state.get('issue_number')}",
        pr_title=pr_title,
        pr_body=pr_body,
        diff_content=state.get("current_patch", ""),
        verified_base_sha=verified_base_sha,
    )

    # Persist PR in DB
    db = SessionLocal()
    try:
        run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
        if run:
            run.status = "completed"
            run.final_verdict = "approved"
            run.pr_url = pr_url
            run.pr_number = pr_num
            run.error_message = None

        pr_record = PullRequest(
            run_id=run_id,
            github_pr_url=pr_url,
            github_pr_number=pr_num,
            branch_name=branch_name,
            title=pr_title,
            body=pr_body,
            status="open"
        )
        db.add(pr_record)
        db.commit()
    finally:
        db.close()

    await event_manager.emit(AgentEvent(
        run_id=run_id,
        agent_type="system",
        status="completed",
        message=f"Pull Request created successfully: {pr_url}",
        data={"pr_url": pr_url, "pr_number": pr_num}
    ))

    return {
        "status": "completed",
        "final_verdict": "approved",
        "pr_url": pr_url,
        "pr_number": pr_num
    }


async def fail_node(state: PatchPilotState) -> Dict[str, Any]:
    run_id = state["run_id"]
    test_report = state.get("test_report") or {}
    status = "failed"
    if not state.get("prompt_tokens_available", True):
        error_msg = (
            "Analysis stopped because token usage could not be verified for at least one Gemini request. "
            "This can happen when a response omits usage totals or when a server error leaves usage unknown. "
            "Retry the analysis to start with a fresh token budget."
        )
    elif state.get("total_tokens", 0) > state.get("token_budget", 100000):
        error_msg = f"Analysis stopped after exceeding the configured token budget ({state.get('token_budget')})."
    elif state.get("no_change_reason"):
        status = "no_change"
        error_msg = state["no_change_reason"]
    elif (state.get("reviewer_verdict") or "").upper() == "UNABLE_TO_VERIFY":
        error_msg = "Analysis stopped because the Reviewer could not verify the patch from available evidence."
        comments = state.get("reviewer_comments") or []
        review_summary = str(comments[:3])
        if comments:
            error_msg += f" Reviewer findings: {review_summary[:900]}"
    elif test_report.get("failure_category") in {
        "docker_unavailable", "docker_infrastructure", "execution_timeout",
        "test_report_unavailable", "test_collection_or_runner_error", "test_runner_error", "no_tests", "dependency_failure",
    } or test_report.get("overall_verdict") == "error":
        category = test_report.get("failure_category", "test_execution_error")
        detail = str(test_report.get("condensed_logs") or "").strip()
        error_msg = f"Analysis stopped during testing ({category}); the Coder was not retried for an environment or test-runner failure."
        if detail:
            error_msg += f" Details: {detail[:900]}"
    else:
        error_msg = f"Analysis failed: retry budget of {state.get('max_attempts', 3)} attempts exhausted without passing tests and review."
        last_feedback = str(state.get("feedback") or "").strip()
        if last_feedback:
            error_msg += f" Last failure details: {last_feedback[:900]}"

    db = SessionLocal()
    try:
        run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
        if run:
            run.status = status
            run.final_verdict = status
            run.error_message = error_msg
        db.commit()
    finally:
        db.close()

    await event_manager.emit(AgentEvent(
        run_id=run_id,
        agent_type="system",
        status="completed" if status == "no_change" else "failed",
        message=error_msg
    ))

    return {
        "status": status,
        "final_verdict": status,
        "error_message": error_msg
    }


# Compile LangGraph Workflow
def build_patchpilot_graph():
    builder = StateGraph(PatchPilotState)

    builder.add_node("planner", planner_node)
    builder.add_node("coder", coder_node)
    builder.add_node("tester", tester_node)
    builder.add_node("reviewer", reviewer_node)
    builder.add_node("open_pr", open_pr_node)
    builder.add_node("fail", fail_node)

    builder.set_entry_point("planner")
    builder.add_conditional_edges("planner", after_planner)
    builder.add_conditional_edges("coder", after_coder)
    builder.add_conditional_edges("tester", after_tests)
    builder.add_conditional_edges("reviewer", after_review)
    builder.add_edge("open_pr", END)
    builder.add_edge("fail", END)

    return builder.compile()


patchpilot_workflow = build_patchpilot_graph()
