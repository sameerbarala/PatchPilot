"""Tests for FastAPI endpoints."""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.integrations.docker import DockerSandbox

client = TestClient(app)


def test_health():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_pr_retry_failure_clears_stale_publishing_status(tmp_path, monkeypatch):
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.api.routes.pr import retry_pull_request_creation
    from app.database.session import Base
    from app.models.models import AgentExecution, AnalysisRun, Patch, Repository, TestReport

    engine = create_engine(f"sqlite:///{tmp_path / 'runs.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    issue_url = "https://github.com/example/project/issues/1"
    monkeypatch.chdir(tmp_path)
    with sessions() as db:
        run = AnalysisRun(
            repository=Repository(name="project", full_name="example/project", github_url=issue_url),
            issue_url=issue_url, status="failed", error_message="Failed to create GitHub pull request",
        )
        db.add(run)
        db.flush()
        run_id = run.id
        db.add_all([
            AgentExecution(run_id=run_id, agent_type="planner", attempt_number=1),
            AgentExecution(run_id=run_id, agent_type="reviewer", attempt_number=1, output_data={"verdict": "APPROVE"}),
            Patch(run_id=run_id, attempt_number=1, diff_content="approved patch", is_valid=True),
            TestReport(run_id=run_id, attempt_number=1, overall_verdict="passed"),
        ])
        db.commit()
        (tmp_path / "workspaces" / f"run_{run_id}" / ".git").mkdir(parents=True)

        async def fail_publish(state):
            with sessions() as publishing_db:
                publishing_db.get(AnalysisRun, run_id).status = "publishing"
                publishing_db.commit()
            raise RuntimeError("Failed to create GitHub pull request: push rejected")

        monkeypatch.setattr("app.api.routes.pr.open_pr_node", fail_publish)
        with pytest.raises(HTTPException, match="push rejected"):
            await retry_pull_request_creation(run_id, db)

    with sessions() as db:
        assert db.get(AnalysisRun, run_id).status == "failed"


def test_root():
    res = client.get("/")
    assert res.status_code == 200
    assert res.json()["name"] == "PatchPilot"


def test_startup_recovers_interrupted_runs(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database.session import Base
    from app.models.models import AnalysisRun

    engine = create_engine(f"sqlite:///{tmp_path / 'runs.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr("app.services.workflow_service.SessionLocal", sessions)
    with sessions() as db:
        issue_url = "https://github.com/example/calculator/issues/1"
        interrupted = AnalysisRun(issue_url=issue_url, status="coding", current_attempt=2)
        finished = AnalysisRun(issue_url=issue_url, status="completed")
        db.add_all([interrupted, finished])
        db.commit()
        interrupted_id, finished_id = interrupted.id, finished.id

    for _ in range(2):
        with TestClient(app):
            pass

    with sessions() as db:
        interrupted = db.get(AnalysisRun, interrupted_id)
        assert interrupted.status == "failed"
        assert "restarted during coding" in interrupted.error_message
        assert len(interrupted.agent_executions) == 1
        assert interrupted.agent_executions[0].agent_type == "coder"
        assert interrupted.agent_executions[0].attempt_number == 2
        assert db.get(AnalysisRun, finished_id).status == "completed"


def test_github_status():
    res = client.get("/api/github/status")
    assert res.status_code == 200
    data = res.json()
    assert "token_configured" in data


def test_dashboard_stats():
    res = client.get("/api/runs/stats")
    assert res.status_code == 200
    data = res.json()
    assert "total_repos" in data
    assert "total_issues" in data


def test_settings_get():
    res = client.get("/api/settings/")
    assert res.status_code == 200
    data = res.json()
    assert data["llm_provider"] == "gemini"
    assert data["max_attempts"] == 3


def test_validate_issue(monkeypatch):
    monkeypatch.setattr("app.integrations.github.settings.GITHUB_TOKEN", "")
    res = client.post("/api/github/validate-issue", json={"url": "https://github.com/psf/requests/issues/100"})
    assert res.status_code == 503
    assert "GITHUB_TOKEN" in res.json()["detail"]


def test_repository_listing_requires_github_credentials(monkeypatch):
    monkeypatch.setattr("app.integrations.github.settings.GITHUB_TOKEN", "")
    res = client.get("/api/github/repos")
    assert res.status_code == 503
    assert "GITHUB_TOKEN" in res.json()["detail"]


def test_sandbox_refuses_host_execution_without_docker(tmp_path):
    sandbox = DockerSandbox()
    sandbox._docker_client = None
    result = sandbox.run_tests(str(tmp_path))
    assert result.exit_code != 0
    assert result.docker_status == "unavailable"
    assert "refusing to execute" in result.stderr


def test_start_analysis_requires_github_credentials(monkeypatch):
    monkeypatch.setattr("app.integrations.github.settings.GITHUB_TOKEN", "")
    res = client.post("/api/analysis/start", json={"issue_url": "https://github.com/psf/requests/issues/100"})
    assert res.status_code == 503
    assert "GITHUB_TOKEN" in res.json()["detail"]
