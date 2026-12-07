"""Pydantic schemas for request and response validation."""
from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, ConfigDict


# Repository Schemas
class RepositoryBase(BaseModel):
    github_url: str
    full_name: str
    name: str
    description: Optional[str] = None
    default_branch: str = "main"
    language: str = "Python"


class RepositoryCreate(BaseModel):
    github_url: str
    description: Optional[str] = None


class RepositoryResponse(RepositoryBase):
    id: str
    is_connected: bool
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# Issue Validation Schemas
class IssueValidation(BaseModel):
    url: str


class IssueValidationResponse(BaseModel):
    valid: bool
    issue_number: Optional[int] = None
    title: Optional[str] = None
    body: Optional[str] = None
    repo_full_name: Optional[str] = None
    error: Optional[str] = None


class GitHubIssueOption(BaseModel):
    issue_number: int
    title: str
    body: str
    url: str
    repo_full_name: str


# Patch Schemas
class PatchResponse(BaseModel):
    id: str
    attempt_number: int
    diff_content: str
    modified_files: Optional[List[str]] = None
    explanation: Optional[str] = None
    is_valid: bool
    validation_errors: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# Test Report Schemas
class TestReportResponse(BaseModel):
    id: str
    attempt_number: int
    docker_status: str
    total_tests: int
    passed_tests: int
    failed_tests: int
    skipped_tests: int
    execution_time_ms: int
    failure_details: Optional[Any] = None
    reproduction_test_status: Optional[str] = None
    reproduction_test_code: Optional[str] = None
    condensed_logs: Optional[str] = None
    overall_verdict: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# Pull Request Schemas
class PullRequestAction(BaseModel):
    verdict: str = Field(..., description="'approve' or 'reject'")
    comment: Optional[str] = None


class PullRequestResponse(BaseModel):
    id: str
    run_id: str
    github_pr_url: Optional[str] = None
    github_pr_number: Optional[int] = None
    branch_name: str
    title: str
    body: Optional[str] = None
    status: str
    human_verdict: Optional[str] = None
    human_comment: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# Agent Execution Schemas
class AgentExecutionResponse(BaseModel):
    id: str
    run_id: str
    agent_type: str
    attempt_number: int
    status: str
    input_summary: Optional[str] = None
    output_summary: Optional[str] = None
    output_data: Optional[Any] = None
    execution_time_ms: int
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# Token Usage Schemas
class TokenUsageResponse(BaseModel):
    id: str
    agent_type: str
    attempt_number: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    llm_calls: int
    model_name: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class TokenUsageSummary(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_calls: int = 0
    token_budget: int = 100000
    usage_available: bool = False
    by_agent: Dict[str, Dict[str, int]] = Field(default_factory=dict)


# Analysis Run Schemas
class AnalysisRunCreate(BaseModel):
    issue_url: str
    repository_id: Optional[str] = None


class AnalysisRunResponse(BaseModel):
    id: str
    repository_id: Optional[str] = None
    issue_url: str
    issue_number: Optional[int] = None
    issue_title: Optional[str] = None
    issue_body: Optional[str] = None
    status: str
    current_attempt: int
    max_attempts: int
    final_verdict: Optional[str] = None
    error_message: Optional[str] = None
    pr_url: Optional[str] = None
    pr_number: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    agent_executions: List[AgentExecutionResponse] = []
    patches: List[PatchResponse] = []
    test_reports: List[TestReportResponse] = []
    pull_request: Optional[PullRequestResponse] = None
    model_config = ConfigDict(from_attributes=True)


class AnalysisRunListResponse(BaseModel):
    id: str
    repository_name: Optional[str] = None
    issue_url: str
    issue_title: Optional[str] = None
    status: str
    current_attempt: int
    final_verdict: Optional[str] = None
    pr_url: Optional[str] = None
    total_tokens: int = 0
    created_at: datetime
    completed_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


# Dashboard Stats Schemas
class DashboardStats(BaseModel):
    total_repos: int = 0
    total_issues: int = 0
    successful_fixes: int = 0
    failed_attempts: int = 0
    prs_created: int = 0
    total_tokens: int = 0
    avg_attempts: float = 0.0


# SSE Event Schema
class AgentEvent(BaseModel):
    run_id: str
    agent_type: str
    status: str
    message: str
    data: Optional[Dict[str, Any]] = None
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


# Settings Schemas
class SettingsUpdate(BaseModel):
    llm_provider: Optional[Literal["gemini"]] = None
    llm_model: Optional[str] = None
    token_budget: Optional[int] = Field(default=None, ge=1000, le=1000000)
    max_attempts: Optional[int] = Field(default=None, ge=1, le=3)
    docker_timeout: Optional[int] = Field(default=None, ge=10, le=600)


class SettingsResponse(BaseModel):
    llm_provider: str
    llm_model: str
    token_budget: int
    max_attempts: int
    docker_timeout: int
    github_connected: bool
    docker_configured: bool
    gemini_key_configured: bool


class GitHubConnectionStatus(BaseModel):
    connected: bool
    username: Optional[str] = None
    token_configured: bool
    accessible_repos_count: int = 0
    error: Optional[str] = None
