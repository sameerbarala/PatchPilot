"""Tests for LangGraph conditional edge routing and attempt bounds."""
import pytest
from app.graph.routing import after_coder, after_tests, after_review
from app.graph.state import PatchPilotState


def test_after_tests_success_routes_to_reviewer():
    state: PatchPilotState = {
        "current_attempt": 1,
        "max_attempts": 3,
        "test_report": {"overall_verdict": "passed"}
    }
    next_node = after_tests(state)
    assert next_node == "reviewer"


def test_invalid_patch_can_use_third_coder_attempt():
    assert after_coder({"patch_valid": False, "current_attempt": 3, "max_attempts": 3}) == "coder"
    assert after_coder({"patch_valid": False, "current_attempt": 4, "max_attempts": 3}) == "fail"


def test_after_tests_failure_retries_coder():
    state: PatchPilotState = {
        "current_attempt": 1,
        "max_attempts": 3,
        "test_report": {"overall_verdict": "failed"}
    }
    next_node = after_tests(state)
    assert next_node == "coder"


def test_after_tests_exhausted_routes_to_fail():
    state: PatchPilotState = {
        "current_attempt": 4,
        "max_attempts": 3,
        "test_report": {"overall_verdict": "failed"}
    }
    next_node = after_tests(state)
    assert next_node == "fail"


@pytest.mark.parametrize(
    "category",
    [
        "docker_unavailable",
        "docker_infrastructure",
        "execution_timeout",
        "test_report_unavailable",
        "test_collection_or_runner_error",
        "test_runner_error",
        "no_tests",
    ],
)
def test_infrastructure_and_setup_failures_do_not_consume_coder_attempts(category):
    state: PatchPilotState = {
        "current_attempt": 1,
        "max_attempts": 3,
        "test_report": {"overall_verdict": "error", "failure_category": category},
    }
    assert after_tests(state) == "fail"


def test_real_assertion_failure_still_routes_to_coder():
    state: PatchPilotState = {
        "current_attempt": 1,
        "max_attempts": 3,
        "test_report": {"overall_verdict": "failed", "failure_category": "test_failures"},
    }
    assert after_tests(state) == "coder"


def test_after_tests_uses_third_coder_attempt():
    state: PatchPilotState = {
        "current_attempt": 3,
        "max_attempts": 3,
        "test_report": {"overall_verdict": "failed"}
    }
    assert after_tests(state) == "coder"


def test_after_review_approved_routes_to_open_pr():
    state: PatchPilotState = {
        "current_attempt": 1,
        "max_attempts": 3,
        "reviewer_verdict": "APPROVE"
    }
    next_node = after_review(state)
    assert next_node == "open_pr"


def test_after_review_revise_retries_coder():
    state: PatchPilotState = {
        "current_attempt": 2,
        "max_attempts": 3,
        "reviewer_verdict": "REVISE"
    }
    next_node = after_review(state)
    assert next_node == "coder"


def test_after_review_exhausted_routes_to_fail():
    state: PatchPilotState = {
        "current_attempt": 4,
        "max_attempts": 3,
        "reviewer_verdict": "REVISE"
    }
    next_node = after_review(state)
    assert next_node == "fail"


def test_after_review_uses_third_coder_attempt():
    state: PatchPilotState = {
        "current_attempt": 3,
        "max_attempts": 3,
        "reviewer_verdict": "REVISE"
    }
    assert after_review(state) == "coder"


def test_reviewer_unable_to_verify_stops_without_retrying_coder():
    state: PatchPilotState = {
        "current_attempt": 1,
        "max_attempts": 3,
        "reviewer_verdict": "UNABLE_TO_VERIFY",
    }
    assert after_review(state) == "fail"


def test_token_budget_exceeded_stops_before_coder():
    from app.graph.routing import after_planner
    assert after_planner({"total_tokens": 101, "token_budget": 100}) == "fail"


def test_missing_token_measurements_stop_budgeted_workflow():
    from app.graph.routing import after_planner
    assert after_planner({"prompt_tokens_available": False, "total_tokens": 0}) == "fail"
