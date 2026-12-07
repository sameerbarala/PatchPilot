"""Application settings and system health diagnostic endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.models import ApplicationSettings
from app.schemas.schemas import SettingsResponse, SettingsUpdate
from app.core.config import settings
from app.integrations.docker import DockerSandbox
from app.integrations.github import GitHubClient
from app.integrations.llm import LLMClient

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/", response_model=SettingsResponse)
def get_settings(db: Session = Depends(get_db)):
    app_settings = db.query(ApplicationSettings).first()
    if not app_settings:
        app_settings = ApplicationSettings(
            llm_provider=settings.LLM_PROVIDER,
            llm_model=settings.LLM_MODEL,
            token_budget=settings.TOKEN_BUDGET,
            max_attempts=settings.MAX_ATTEMPTS,
            docker_timeout=settings.DOCKER_TIMEOUT
        )
        db.add(app_settings)
        db.commit()
        db.refresh(app_settings)

    gh = GitHubClient()
    sandbox = DockerSandbox()
    llm = LLMClient()

    return SettingsResponse(
        llm_provider=app_settings.llm_provider,
        llm_model=app_settings.llm_model,
        token_budget=app_settings.token_budget,
        max_attempts=app_settings.max_attempts,
        docker_timeout=app_settings.docker_timeout,
        github_connected=gh.is_configured(),
        docker_configured=sandbox.is_available(),
        gemini_key_configured=llm.is_configured()
    )


@router.put("/", response_model=SettingsResponse)
def update_settings(update_data: SettingsUpdate, db: Session = Depends(get_db)):
    app_settings = db.query(ApplicationSettings).first()
    if not app_settings:
        app_settings = ApplicationSettings()
        db.add(app_settings)

    if update_data.llm_provider is not None:
        app_settings.llm_provider = update_data.llm_provider
    if update_data.llm_model is not None:
        app_settings.llm_model = update_data.llm_model
    if update_data.token_budget is not None:
        app_settings.token_budget = update_data.token_budget
    if update_data.max_attempts is not None:
        app_settings.max_attempts = update_data.max_attempts
    if update_data.docker_timeout is not None:
        app_settings.docker_timeout = update_data.docker_timeout

    db.commit()
    db.refresh(app_settings)

    gh = GitHubClient()
    sandbox = DockerSandbox()
    llm = LLMClient()

    return SettingsResponse(
        llm_provider=app_settings.llm_provider,
        llm_model=app_settings.llm_model,
        token_budget=app_settings.token_budget,
        max_attempts=app_settings.max_attempts,
        docker_timeout=app_settings.docker_timeout,
        github_connected=gh.is_configured(),
        docker_configured=sandbox.is_available(),
        gemini_key_configured=llm.is_configured()
    )


@router.get("/docker-status")
def get_docker_status():
    sandbox = DockerSandbox()
    available = sandbox.is_available()
    return {
        "available": available,
        "mode": "Docker Isolated Container" if available else "Unavailable; execution is disabled",
        "limits": {
            "network": "disabled (network_mode=none)",
            "memory": settings.DOCKER_MEM_LIMIT,
            "cpus": settings.DOCKER_CPU_LIMIT,
            "pids_limit": 64,
            "user": "non-root (sandbox)"
        }
    }


@router.get("/llm-status")
def get_llm_status():
    llm = LLMClient()
    return {
        "configured": llm.is_configured(),
        "provider": settings.LLM_PROVIDER,
        "model": settings.LLM_MODEL,
        "token_budget": settings.TOKEN_BUDGET
    }
