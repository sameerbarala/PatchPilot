"""Run history and dashboard metrics routes."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from app.database.session import get_db
from app.models.models import (
    AnalysisRun,
    Repository,
    PullRequest,
    TokenUsage
)
from app.schemas.schemas import (
    AnalysisRunListResponse,
    AnalysisRunResponse,
    DashboardStats
)

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("/", response_model=List[AnalysisRunListResponse])
def list_runs(
    status: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db)
):
    query = db.query(AnalysisRun).order_by(AnalysisRun.created_at.desc())
    if status:
        query = query.filter(AnalysisRun.status == status)

    runs = query.limit(limit).all()
    results = []
    for r in runs:
        repo_name = r.repository.full_name if r.repository else "Unknown"
        # Total tokens
        tok_sum = db.query(func.sum(TokenUsage.total_tokens)).filter(TokenUsage.run_id == r.id).scalar() or 0

        results.append(AnalysisRunListResponse(
            id=r.id,
            repository_name=repo_name,
            issue_url=r.issue_url,
            issue_title=r.issue_title,
            status=r.status,
            current_attempt=r.current_attempt,
            final_verdict=r.final_verdict,
            pr_url=r.pr_url,
            total_tokens=tok_sum,
            created_at=r.created_at,
            completed_at=r.completed_at
        ))
    return results


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(db: Session = Depends(get_db)):
    total_repos = db.query(Repository).count()
    total_issues = db.query(AnalysisRun).count()
    successful_fixes = db.query(AnalysisRun).filter(AnalysisRun.final_verdict == "approved").count()
    failed_attempts = db.query(AnalysisRun).filter(AnalysisRun.final_verdict == "failed").count()
    prs_created = db.query(PullRequest).count()

    total_tokens = db.query(func.sum(TokenUsage.total_tokens)).scalar() or 0
    avg_attempts = db.query(func.avg(AnalysisRun.current_attempt)).filter(AnalysisRun.final_verdict == "approved").scalar() or 0.0

    return DashboardStats(
        total_repos=total_repos,
        total_issues=total_issues,
        successful_fixes=successful_fixes,
        failed_attempts=failed_attempts,
        prs_created=prs_created,
        total_tokens=int(total_tokens),
        avg_attempts=round(float(avg_attempts), 2)
    )


@router.get("/{run_id}", response_model=AnalysisRunResponse)
def get_run_details(run_id: str, db: Session = Depends(get_db)):
    run = db.query(AnalysisRun).filter(AnalysisRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run
