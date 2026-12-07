from pathlib import Path

from app.agents.tester import TesterAgent as PatchTester
from app.integrations.docker import DockerSandbox as Sandbox, TestExecutionResult as ExecutionResult
from app.agents.prompts import CODER_SYSTEM_PROMPT, TESTER_PROMPT


def junit(tmp_path: Path, case: str, *, tests: int = 1) -> str:
    path = tmp_path / "report.xml"
    path.write_text(
        f'<testsuite tests="{tests}">{case}</testsuite>', encoding="utf-8"
    )
    return str(path)


def test_stdout_exception_text_does_not_fail_a_passing_test(tmp_path):
    report = junit(tmp_path, '<testcase classname="test_cli" name="test_expected_error"/>')
    result = Sandbox._parse_pytest_output(
        0,
        "ValueError: expected\nTraceback (most recent call last):\nSystemExit: 1",
        "",
        10,
        False,
        "completed",
        junit_path=report,
    )

    assert result.failure_category == "none"
    assert result.total_tests == result.passed_tests == 1
    assert result.failed_tests == result.error_tests == 0


def test_junit_failure_preserves_test_id_and_assertion_difference(tmp_path):
    report = junit(
        tmp_path,
        '<testcase classname="test_config" name="test_length"><failure message="assert 12 == 20">E assert 12 == 20</failure></testcase>',
    )
    result = Sandbox._parse_pytest_output(1, "", "", 10, False, "completed", report)

    assert result.failure_category == "test_failures"
    assert result.failed_test_names == ["test_config::test_length"]
    assert "assert 12 == 20" in result.condensed_logs


def test_junit_error_is_distinguished_from_assertion_failure(tmp_path):
    report = junit(
        tmp_path,
        '<testcase classname="test_config" name="test_parse"><error message="JSONDecodeError">invalid json</error></testcase>',
    )
    result = Sandbox._parse_pytest_output(1, "", "", 10, False, "completed", report)

    assert result.failure_category == "test_execution_error"
    assert result.error_test_names == ["test_config::test_parse"]
    assert result.failed_tests == 0


def test_missing_dependency_is_classified_only_from_junit_error_record(tmp_path):
    report = junit(
        tmp_path,
        '<testcase classname="test_imports" name="test_module"><error message="ModuleNotFoundError: No module named pkg">ModuleNotFoundError: No module named pkg</error></testcase>',
    )
    result = Sandbox._parse_pytest_output(
        1, "ValueError: ModuleNotFoundError", "", 10, False, "completed", report
    )
    assert result.failure_category == "dependency_failure"


def test_test_output_redacts_configured_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr("app.integrations.docker.settings.GITHUB_TOKEN", "ghp-test-secret")
    report = junit(tmp_path, '<testcase classname="test_cli" name="test_output"/>')
    result = Sandbox._parse_pytest_output(
        0, "printed ghp-test-secret", "", 10, False, "completed", report
    )
    assert "ghp-test-secret" not in result.stdout
    assert "[redacted]" in result.stdout


def test_missing_or_invalid_junit_report_is_not_reported_as_pass(tmp_path):
    result = Sandbox._parse_pytest_output(0, "", "", 10, False, "completed")
    malformed = tmp_path / "bad.xml"
    malformed.write_text("<testsuite>", encoding="utf-8")
    malformed_result = Sandbox._parse_pytest_output(
        0, "", "", 10, False, "completed", str(malformed)
    )

    assert result.failure_category == "test_report_unavailable"
    assert malformed_result.failure_category == "test_report_unavailable"


def test_no_tests_is_not_a_successful_test_run():
    result = Sandbox._parse_pytest_output(5, "no tests ran", "", 10, False, "completed")
    assert result.failure_category == "no_tests"
    assert result.total_tests == 0


def test_reproduction_requires_a_real_assertion_failure():
    valid = ExecutionResult(
        exit_code=1,
        total_tests=1,
        failed_tests=1,
        failed_test_names=["test_bug::test_reproduces"],
        docker_status="completed",
        failure_category="test_failures",
    )
    error = valid.model_copy(update={"failure_category": "test_execution_error", "failed_tests": 0, "error_tests": 1})

    assert PatchTester._is_valid_reproduction_baseline(valid)
    assert not PatchTester._is_valid_reproduction_baseline(error)


def test_prompts_ground_reproduction_expectations_in_repository_contract():
    assert "derive expected defaults, precedence, and error behavior" in TESTER_PROMPT
    assert "Never invent surrounding lines" in CODER_SYSTEM_PROMPT
