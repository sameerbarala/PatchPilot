"""SQLAlchemy ORM models for PatchPilot."""
import uuid
from datetime import datetime
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    Text,
    DateTime,
    ForeignKey,
    JSON,
    func
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def generate_uuid():
    return str(uuid.uuid4())


class Repository(Base):
    __tablename__ = "repositories"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    github_url = Column(String(255), unique=True, nullable=False)
    full_name = Column(String(100), nullable=False, index=True)  # owner/repo
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    default_branch = Column(String(50), default="main")
    language = Column(String(50), default="Python")
    is_connected = Column(Boolean, default=True)
    clone_path = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    runs = relationship("AnalysisRun", back_populates="repository", cascade="all, delete-orphan")


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    repository_id = Column(String(36), ForeignKey("repositories.id"), nullable=True)
    issue_url = Column(String(255), nullable=False, index=True)
    issue_number = Column(Integer, nullable=True)
    issue_title = Column(String(255), nullable=True)
    issue_body = Column(Text, nullable=True)
    status = Column(
        String(50),
        default="pending",
        index=True
    )  # pending, running, planning, coding, testing, reviewing, completed, failed
    current_attempt = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)
    final_verdict = Column(String(50), nullable=True)  # approved, rejected, failed, aborted
    error_message = Column(Text, nullable=True)
    pr_url = Column(String(255), nullable=True)
    pr_number = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    # Relationships
    repository = relationship("Repository", back_populates="runs")
    agent_executions = relationship("AgentExecution", back_populates="run", cascade="all, delete-orphan", order_by="AgentExecution.created_at")
    patches = relationship("Patch", back_populates="run", cascade="all, delete-orphan", order_by="Patch.attempt_number")
    test_reports = relationship("TestReport", back_populates="run", cascade="all, delete-orphan", order_by="TestReport.attempt_number")
    pull_request = relationship("PullRequest", back_populates="run", uselist=False, cascade="all, delete-orphan")
    token_usages = relationship("TokenUsage", back_populates="run", cascade="all, delete-orphan")


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("analysis_runs.id"), nullable=False, index=True)
    agent_type = Column(String(50), nullable=False)  # planner, coder, tester, reviewer
    attempt_number = Column(Integer, default=1)
    status = Column(String(50), default="waiting")  # waiting, running, completed, failed, needs_revision
    input_summary = Column(Text, nullable=True)
    output_summary = Column(Text, nullable=True)
    output_data = Column(JSON, nullable=True)
    execution_time_ms = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    run = relationship("AnalysisRun", back_populates="agent_executions")


class Patch(Base):
    __tablename__ = "patches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("analysis_runs.id"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    diff_content = Column(Text, nullable=False)
    modified_files = Column(JSON, nullable=True)  # List of strings
    explanation = Column(Text, nullable=True)
    is_valid = Column(Boolean, default=True)
    validation_errors = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    run = relationship("AnalysisRun", back_populates="patches")


class TestReport(Base):
    __tablename__ = "test_reports"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("analysis_runs.id"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    docker_status = Column(String(50), default="success")  # success, error, timeout, bypassed
    total_tests = Column(Integer, default=0)
    passed_tests = Column(Integer, default=0)
    failed_tests = Column(Integer, default=0)
    skipped_tests = Column(Integer, default=0)
    execution_time_ms = Column(Integer, default=0)
    failure_details = Column(JSON, nullable=True)
    reproduction_test_status = Column(String(50), nullable=True)  # passed, failed, not_run, invalid
    reproduction_test_code = Column(Text, nullable=True)
    condensed_logs = Column(Text, nullable=True)
    overall_verdict = Column(String(50), default="failed")  # passed, failed, error
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    run = relationship("AnalysisRun", back_populates="test_reports")


class PullRequest(Base):
    __tablename__ = "pull_requests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("analysis_runs.id"), unique=True, nullable=False)
    github_pr_url = Column(String(255), nullable=True)
    github_pr_number = Column(Integer, nullable=True)
    branch_name = Column(String(100), nullable=False)
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=True)
    status = Column(String(50), default="open")  # open, approved, rejected, closed
    human_verdict = Column(String(50), nullable=True)  # approved, rejected
    human_comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    run = relationship("AnalysisRun", back_populates="pull_request")


class TokenUsage(Base):
    __tablename__ = "token_usages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    run_id = Column(String(36), ForeignKey("analysis_runs.id"), nullable=False, index=True)
    agent_type = Column(String(50), nullable=False)
    attempt_number = Column(Integer, default=1)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    llm_calls = Column(Integer, default=1)
    model_name = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    run = relationship("AnalysisRun", back_populates="token_usages")


class ApplicationSettings(Base):
    __tablename__ = "application_settings"

    id = Column(Integer, primary_key=True, default=1)
    llm_provider = Column(String(50), default="gemini")
    llm_model = Column(String(100), default="gemini-3.5-flash-lite")
    token_budget = Column(Integer, default=100000)
    max_attempts = Column(Integer, default=3)
    docker_timeout = Column(Integer, default=120)
    github_connected = Column(Boolean, default=False)
    docker_configured = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
