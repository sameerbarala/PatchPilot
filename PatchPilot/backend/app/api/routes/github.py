"""GitHub routes: status, repo listing, issue validation."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from app.database.session import get_db
from app.integrations.github import GitHubClient
from app.schemas.schemas import (
    GitHubConnectionStatus,
    RepositoryResponse,
    RepositoryCreate,
    IssueValidation,
    IssueValidationResponse,
    GitHubIssueOption,
)
from app.models.models import Repository

router = APIRouter(prefix="/github", tags=["github"])


@router.get("/repos/issues", response_model=List[GitHubIssueOption])
def list_repository_issues(repository_url: str):
    gh = GitHubClient()
    if not gh.is_configured():
        raise HTTPException(status_code=503, detail="GitHub is not configured. Set GITHUB_TOKEN in backend/.env.")
    repo_full_name = gh.parse_repository_url(repository_url)
    if not repo_full_name:
        raise HTTPException(
            status_code=422,
            detail="Enter a repository URL like https://github.com/owner/repo or https://github.com/owner/repo.git.",
        )
    try:
        return gh.list_open_issues(repo_full_name)
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/status", response_model=GitHubConnectionStatus)
def get_status():
    gh = GitHubClient()
    return gh.get_user_status()


@router.get("/repos", response_model=List[RepositoryResponse])
def list_repositories(db: Session = Depends(get_db)):
    gh = GitHubClient()
    if not gh.is_configured():
        raise HTTPException(status_code=503, detail="GitHub is not configured. Set GITHUB_TOKEN in backend/.env.")
    repos_data = gh.list_repositories()
    results = []
    for r in repos_data:
        repo = db.query(Repository).filter(Repository.full_name == r["full_name"]).first()
        if not repo:
            repo = Repository(full_name=r["full_name"], name=r["name"], github_url=r["github_url"])
            db.add(repo)
        repo.github_url = r["github_url"]
        repo.name = r["name"]
        repo.description = r.get("description")
        repo.default_branch = r.get("default_branch", "main")
        repo.language = r.get("language", "Unknown")
        repo.is_connected = True
        results.append(repo)
    db.commit()
    return results


@router.post("/repos/connect", response_model=RepositoryResponse)
def connect_repository(repo_in: RepositoryCreate, db: Session = Depends(get_db)):
    gh = GitHubClient()
    if not gh.is_configured():
        raise HTTPException(status_code=503, detail="GitHub is not configured. Set GITHUB_TOKEN in backend/.env.")
    # Check if already exists
    existing = db.query(Repository).filter(Repository.github_url == repo_in.github_url).first()
    if existing:
        return existing

    import re
    match = re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:\.git)?/?", repo_in.github_url)
    if not match:
        raise HTTPException(status_code=422, detail="Enter a repository URL from github.com.")
    full_name = f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    name = full_name.split("/")[-1]
    try:
        remote = gh._gh.get_repo(full_name)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Repository is not accessible: {exc}") from exc

    repo = Repository(
        github_url=repo_in.github_url,
        full_name=full_name,
        name=name,
        description=remote.description or "",
        default_branch=remote.default_branch,
        language=remote.language or "Unknown",
        is_connected=True
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)
    return repo


@router.get("/repos/{repo_id}/tree")
def get_repository_tree(repo_id: str, db: Session = Depends(get_db)):
    gh = GitHubClient()
    if not gh.is_configured():
        raise HTTPException(status_code=503, detail="GitHub is not configured. Set GITHUB_TOKEN in backend/.env.")
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    try:
        remote = gh._gh.get_repo(repo.full_name)
        tree = remote.get_git_tree(remote.default_branch, recursive=True)
        return {
            "repository": repo.full_name,
            "default_branch": remote.default_branch,
            "truncated": tree.truncated,
            "files": [{"path": item.path, "type": item.type} for item in tree.tree[:500]]
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not inspect repository tree: {exc}") from exc


@router.post("/validate-issue", response_model=IssueValidationResponse)
def validate_issue(issue_in: IssueValidation):
    gh = GitHubClient()
    if not gh.is_configured():
        raise HTTPException(status_code=503, detail="GitHub is not configured. Set GITHUB_TOKEN in backend/.env.")
    repo_full_name, issue_num = gh.parse_issue_url(issue_in.url)

    if not repo_full_name or not issue_num:
        return IssueValidationResponse(
            valid=False,
            error="Invalid GitHub issue URL. Expected format: https://github.com/owner/repo/issues/123"
        )

    try:
        details = gh.get_issue_details(repo_full_name, issue_num)
        return IssueValidationResponse(
            valid=True,
            issue_number=issue_num,
            title=details.get("title"),
            body=details.get("body"),
            repo_full_name=repo_full_name
        )
    except Exception as e:
        return IssueValidationResponse(
            valid=False,
            error=str(e)
        )
