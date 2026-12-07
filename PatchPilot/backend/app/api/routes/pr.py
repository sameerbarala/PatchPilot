"""Pull Request human-in-the-loop governance: Approve or Reject (NEVER merges)."""
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import PullRequest, AnalysisRun, AgentExecution, Patch, TestReport
from app.schemas.schemas import PullRequestResponse, PullRequestAction
from app.integrations.github import GitHubClient
from app.graph.workflow import open_pr_node

router = APIRouter(prefix="/pr", tags=["pull_request"])


@router.post("/{run_id}/retry-create")
async def retry_pull_request_creation(run_id: str, db: Session = Depends(get_db)):
    """Retry PR creation from a previously tested and approved patch without rerunning agents."""
    run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Analysis run not found")
    if run.status != "failed" or "Failed to create GitHub pull request" not in (run.error_message or ""):
        raise HTTPException(status_code=409, detail="This run did not fail during pull request creation.")
    if db.query(PullRequest).filter(PullRequest.run_id == run_id).first():
        raise HTTPException(status_code=409, detail="A pull request is already recorded for this run.")

    planner = (
        db.query(AgentExecution).filter_by(run_id=run_id, agent_type="planner")
        .order_by(AgentExecution.attempt_number.desc()).first()
    )
    reviewer = (
        db.query(AgentExecution).filter_by(run_id=run_id, agent_type="reviewer")
        .order_by(AgentExecution.attempt_number.desc(), AgentExecution.created_at.desc()).all()
    )
    reviewer = next((step for step in reviewer if (step.output_data or {}).get("verdict")), None)
    patch = db.query(Patch).filter_by(run_id=run_id).order_by(Patch.attempt_number.desc()).first()
    tests = db.query(TestReport).filter_by(run_id=run_id).order_by(TestReport.attempt_number.desc()).first()
    if not planner or not reviewer or not patch or not tests:
        raise HTTPException(status_code=409, detail="The run is missing required planner, patch, test, or review records.")
    if (reviewer.output_data or {}).get("verdict") != "APPROVE":
        raise HTTPException(status_code=409, detail="The latest reviewer verdict does not approve this patch.")
    if not patch.is_valid or tests.overall_verdict != "passed":
        raise HTTPException(status_code=409, detail="Only a valid, passing patch can be submitted for pull request creation.")
    if not (patch.attempt_number == tests.attempt_number == reviewer.attempt_number):
        raise HTTPException(status_code=409, detail="The patch, tests, and approval are from different attempts.")
    if not run.repository:
        raise HTTPException(status_code=409, detail="The repository for this run is unavailable.")
    workspace = Path("workspaces") / f"run_{run.id}"
    if not (workspace / ".git").is_dir():
        raise HTTPException(status_code=409, detail="The tested checkout is missing. Start a fresh analysis.")

    state = {
        "run_id": run.id,
        "repo_full_name": run.repository.full_name,
        "repo_path": str(workspace),
        "issue_number": run.issue_number,
        "issue_title": run.issue_title,
        "issue_body": run.issue_body or "",
        "planner_output": planner.output_data or {},
        "current_patch": patch.diff_content,
        "patch_explanation": patch.explanation or "",
        "test_report": {
            "docker_status": tests.docker_status,
            "passed_tests": tests.passed_tests,
            "total_tests": tests.total_tests,
        },
        "reviewer_verdict": "APPROVE",
        "reviewer_summary": (reviewer.output_data or {}).get("summary", ""),
        "reviewer_comments": (reviewer.output_data or {}).get("issues", []),
    }
    try:
        return await open_pr_node(state)
    except Exception as exc:
        db.rollback()
        db.refresh(run)
        run.status = "failed"
        run.error_message = str(exc) if str(exc).startswith("Failed to create GitHub pull request") else "Failed to create GitHub pull request. Check that the tested checkout is available."
        db.commit()
        raise HTTPException(status_code=502, detail=run.error_message) from exc


@router.get("/{run_id}", response_model=PullRequestResponse)
def get_pull_request(run_id: str, db: Session = Depends(get_db)):
    pr = db.query(PullRequest).filter(PullRequest.run_id == run_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail="No pull request exists for this run")
    return pr


@router.post("/{run_id}/approve", response_model=PullRequestResponse)
def approve_pull_request(run_id: str, action: PullRequestAction, db: Session = Depends(get_db)):
    """Developer approves the patch. Leaves PR ready for human maintainer to merge on GitHub."""
    pr = db.query(PullRequest).filter(PullRequest.run_id == run_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail="Pull request not found")

    pr.status = "approved"
    pr.human_verdict = "approved"
    pr.human_comment = action.comment or "Patch approved by human reviewer."
    db.commit()
    db.refresh(pr)
    return pr


@router.post("/{run_id}/reject", response_model=PullRequestResponse)
def reject_pull_request(run_id: str, action: PullRequestAction, db: Session = Depends(get_db)):
    """Developer rejects the patch. Closes the PR on GitHub with comment."""
    pr = db.query(PullRequest).filter(PullRequest.run_id == run_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail="Pull request not found")

    run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
    if not run or not run.repository:
        raise HTTPException(status_code=404, detail="Repository for this pull request was not found")
    repo_name = run.repository.full_name

    comment = action.comment or "Patch rejected during human inspection."
    if pr.github_pr_number:
        gh = GitHubClient()
        if not gh.close_pr(repo_name, pr.github_pr_number, comment):
            raise HTTPException(status_code=502, detail="GitHub could not close the pull request. The rejection was not recorded.")

    pr.status = "rejected"
    pr.human_verdict = "rejected"
    pr.human_comment = comment
    db.commit()
    db.refresh(pr)
    return pr
