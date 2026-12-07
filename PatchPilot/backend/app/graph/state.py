"""Shared typed state definition for the LangGraph workflow."""
from typing import TypedDict, Optional, List, Dict, Any


class PatchPilotState(TypedDict, total=False):
    # Run identifiers
    run_id: str
    issue_url: str
    issue_number: int
    issue_title: str
    issue_body: str
    issue_comments: List[str]

    # Repository identifiers
    repo_full_name: str
    repo_path: str
    file_tree: str
    file_summaries: Dict[str, List[str]]
    repo_profile: Dict[str, Any]

    # Agent outputs
    planner_output: Optional[Dict[str, Any]]
    current_patch: Optional[str]
    modified_files: Optional[List[str]]
    patch_explanation: Optional[str]
    reproduction_test: Optional[str]
    reproduction_test_generated: bool
    reproduction_test_validated: bool
    test_report: Optional[Dict[str, Any]]
    reviewer_verdict: Optional[str]
    reviewer_summary: str
    reviewer_comments: Optional[List[Dict[str, Any]]]

    # Retry and bounds
    current_attempt: int
    max_attempts: int
    feedback: Optional[str]

    # Token and timing tracking
    total_tokens: int
    token_budget: int
    prompt_tokens_available: bool
    llm_model: str
    patch_valid: bool
    no_change_reason: str
    prompt_tokens: int
    completion_tokens: int
    agent_token_usage: Dict[str, Dict[str, int]]
    execution_timings: Dict[str, int]

    # Final outcome
    status: str  # planning, coding, testing, reviewing, completed, failed
    final_verdict: Optional[str]
    error_message: Optional[str]
    pr_url: Optional[str]
    pr_number: Optional[int]
