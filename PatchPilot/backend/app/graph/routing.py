"""Conditional routing functions for LangGraph."""
from app.graph.state import PatchPilotState


def after_planner(state: PatchPilotState) -> str:
    if not state.get("prompt_tokens_available", True) or state.get("total_tokens", 0) > state.get("token_budget", 100000):
        return "fail"
    return "coder"


def after_coder(state: PatchPilotState) -> str:
    if not state.get("prompt_tokens_available", True) or state.get("total_tokens", 0) > state.get("token_budget", 100000):
        return "fail"
    if state.get("no_change_reason"):
        return "fail"
    if state.get("patch_valid") is False:
        return "coder" if state.get("current_attempt", 1) <= state.get("max_attempts", 3) else "fail"
    return "tester"


def after_tests(state: PatchPilotState) -> str:
    """Route after test execution: to reviewer if tests pass, to coder if attempts remain, else to fail."""
    test_report = state.get("test_report") or {}
    attempt = state.get("current_attempt", 1)
    max_attempts = state.get("max_attempts", 3)

    if not state.get("prompt_tokens_available", True) or state.get("total_tokens", 0) > state.get("token_budget", 100000):
        return "fail"

    if test_report.get("failure_category") in {
        "docker_unavailable", "docker_infrastructure", "execution_timeout",
        "test_report_unavailable", "test_collection_or_runner_error", "test_runner_error", "no_tests", "dependency_failure",
    } or test_report.get("overall_verdict") == "error":
        return "fail"

    if test_report.get("overall_verdict") == "passed":
        return "reviewer"

    if attempt <= max_attempts:
        return "coder"

    return "fail"


def after_review(state: PatchPilotState) -> str:
    """Route after review: to open_pr if approved, to coder if revision requested and attempts remain, else to fail."""
    reviewer_verdict = (state.get("reviewer_verdict") or "").upper()
    attempt = state.get("current_attempt", 1)
    max_attempts = state.get("max_attempts", 3)

    if not state.get("prompt_tokens_available", True) or state.get("total_tokens", 0) > state.get("token_budget", 100000):
        return "fail"

    if reviewer_verdict == "APPROVE":
        return "open_pr"

    if reviewer_verdict == "UNABLE_TO_VERIFY":
        return "fail"

    if attempt <= max_attempts:
        return "coder"

    return "fail"
