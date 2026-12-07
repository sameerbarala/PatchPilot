import os
import pytest

from app.agents.coder import CoderAgent
from app.agents.planner import PlannerAgent
from app.agents.reviewer import ReviewerAgent
from app.agents.tester import TesterAgent as PatchTester
from app.integrations.docker import TestExecutionResult as ExecutionResult
from app.integrations.llm import LLMResponse
from app.services.workflow_service import WorkflowService


class StubLLM:
    def __init__(self, payload):
        self.payload = payload

    async def generate(self, **kwargs):
        return LLMResponse(content="{}", parsed_json=self.payload)


@pytest.mark.asyncio
async def test_planner_rejects_missing_required_output_fields():
    with pytest.raises(ValueError, match="Planner output failed schema validation"):
        await PlannerAgent(StubLLM({"root_cause": "unclear"})).run(
            "issue", "body", [], "src/app.py", {}
        )


@pytest.mark.asyncio
async def test_coder_rejects_incomplete_structured_output():
    with pytest.raises(ValueError, match="Coder output failed schema validation"):
        await CoderAgent(StubLLM({"diff": "--- a/a.py\n+++ b/a.py"})).run(
            "plan", {"a.py": "def f(): pass"}
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("excerpt, expected", [
    ("def subtract(a, b):\n    return a - b", True),
    ("def subtract(a, b):\n    return a + b", False),
    ("", False),
])
async def test_coder_requires_current_source_evidence_for_no_patch(excerpt, expected):
    from app.graph.routing import after_coder

    result = await CoderAgent(StubLLM({
        "diff": "",
        "modified_files": [],
        "explanation": "The requested subtraction is present.",
        "expected_behavior": "Return the difference.",
        "no_change_path": "calculator.py",
        "no_change_excerpt": excerpt,
    })).run("check the issue", {"calculator.py": "def subtract(a, b):\n    return a - b\n"})

    assert result.no_change is expected
    assert not result.is_valid
    assert after_coder({
        "current_attempt": 2,
        "patch_valid": result.is_valid,
        "no_change_reason": result.explanation if result.no_change else "",
    }) == ("fail" if expected else "coder")


@pytest.mark.asyncio
async def test_coder_keeps_test_protection_failure_when_retry_quotes_existing_test():
    path = "tests/test_textutils.py"
    excerpt = 'def test_basic():\n    assert is_palindrome("level")'
    rejection = (
        f"Constraint violation: Coder attempted to modify existing test file '{path}'. "
        "Existing tests are strictly protected."
    )
    result = await CoderAgent(StubLLM({
        "diff": "", "modified_files": [],
        "explanation": "Existing tests are protected.",
        "expected_behavior": "No changes.",
        "no_change_path": path,
        "no_change_excerpt": excerpt,
    })).run("add missing edge cases", {path: excerpt}, attempt_number=2, feedback=rejection)

    assert not result.no_change
    assert not result.is_valid
    assert rejection in result.validation_error


@pytest.mark.asyncio
async def test_coder_repairs_missing_prefix_only_for_new_test_module(tmp_path):
    path = "test_coverage.py"
    diff = (
        f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,4 @@\n"
        "+from calculator import add\n+\ndef test_add():\n+    assert add(2, 3) == 5\n"
    )
    coder = CoderAgent(StubLLM({
        "diff": diff, "modified_files": [path],
        "explanation": "Add coverage.", "expected_behavior": "Check addition.",
    }))

    result = await coder.run("add coverage", {}, repo_path=str(tmp_path))
    assert result.is_valid
    assert "\n+def test_add():\n" in result.diff
    assert not (tmp_path / path).exists()

    (tmp_path / path).write_text("def test_existing():\n    assert True\n")
    result = await coder.run("add coverage", {}, repo_path=str(tmp_path))
    assert not result.is_valid
    assert "Existing tests are strictly protected" in result.validation_error


@pytest.mark.asyncio
@pytest.mark.parametrize("replace_existing", [False, True])
async def test_coder_relocates_only_standalone_test_additions(tmp_path, replace_existing):
    source = "from calculator import add\n\ndef test_basic():\n    assert add(1, 1) == 2\n"
    original = tmp_path / "test_math.py"
    original.write_text(source)
    context = " def test_basic():\n     assert add(1, 1) == 2\n"
    if replace_existing:
        context = context.replace("     assert", "-    assert") + "+    assert True\n"
    diff = (
        "--- a/test_math.py\n+++ b/test_math.py\n@@ -3,2 +3,5 @@\n"
        + context + "+\n+def test_extra():\n+    assert add(2, 3) == 5\n"
    )
    coder = CoderAgent(StubLLM({
        "diff": diff, "modified_files": ["test_math.py"],
        "explanation": "Add a case.", "expected_behavior": "Check addition.",
    }))
    result = await coder.run("add coverage", {}, repo_path=str(tmp_path))
    assert original.read_text() == source
    assert result.is_valid is not replace_existing
    if not replace_existing:
        assert result.modified_files == ["test_patchpilot_test_math.py"]
        assert "+from calculator import add" in result.diff
        assert "+def test_extra():" in result.diff


@pytest.mark.asyncio
async def test_reviewer_rejects_malformed_review_schema():
    with pytest.raises(ValueError, match="Reviewer output failed schema validation"):
        await ReviewerAgent(StubLLM({"verdict": "APPROVE"})).run(
            "issue", "body", [], "diff", "tests passed"
        )


@pytest.mark.asyncio
async def test_reviewer_only_routes_actionable_blocking_findings_for_repair():
    payload = {
        "verdict": "REVISE",
        "summary": "One optional style suggestion.",
        "issues": [{
            "severity": "low",
            "blocking": False,
            "description": "Consider a clearer name.",
            "file": "src.py",
            "suggestion": "Rename the local variable.",
        }],
        "safety_assessment": "No risks found.",
        "is_minimal": True,
        "test_coverage_assessment": "Coverage is adequate.",
    }
    result = await ReviewerAgent(StubLLM(payload)).run("issue", "body", [], "diff", "passed")
    assert result.verdict == "UNABLE_TO_VERIFY"


@pytest.mark.asyncio
async def test_reviewer_preserves_blocking_rejection():
    payload = {
        "verdict": "APPROVE",
        "summary": "The change still breaks the requested behavior.",
        "issues": [{
            "severity": "critical",
            "blocking": True,
            "description": "The patch does not implement the acceptance criteria.",
            "file": "src.py",
            "suggestion": "Apply the requested behavior.",
        }],
        "safety_assessment": "No additional risks.",
        "is_minimal": True,
        "test_coverage_assessment": "Insufficient.",
    }
    result = await ReviewerAgent(StubLLM(payload)).run("issue", "body", [], "diff", "passed")
    assert result.verdict == "REVISE"


@pytest.mark.asyncio
async def test_tester_rejects_incomplete_reproduction_schema():
    with pytest.raises(ValueError, match="Tester output failed schema validation"):
        await PatchTester(llm_client=StubLLM({"reproduction_test": ""})).generate_reproduction_test(
            "issue", "body", {}
        )


def test_workflow_errors_redact_configured_credentials(monkeypatch):
    monkeypatch.setattr("app.services.workflow_service.settings.GITHUB_TOKEN", "ghp-secret-value")
    monkeypatch.setattr("app.services.workflow_service.settings.GEMINI_API_KEY", "gemini-secret-value")
    message = WorkflowService._redact_error("token ghp-secret-value and gemini-secret-value")
    assert "ghp-secret-value" not in message
    assert "gemini-secret-value" not in message
    assert message.count("[redacted]") == 2


def test_tester_preserves_repo_symlinks_and_captures_review_context(tmp_path):
    class InspectingSandbox:
        def __init__(self):
            self.calls = 0
            self.observed_symlink = False

        def run_tests(self, repo_path, test_file=None):
            self.calls += 1
            self.observed_symlink = self.observed_symlink or os.path.islink(
                os.path.join(repo_path, "outside-link")
            )
            return ExecutionResult(
                exit_code=0,
                total_tests=1,
                passed_tests=1,
                docker_status="completed",
                failure_category="none",
            )

    root = tmp_path / "repo"
    root.mkdir()
    (root / "src.py").write_text("value = 1\n", encoding="utf-8")
    secret = tmp_path / "outside-secret.txt"
    secret.write_text("must not be copied", encoding="utf-8")
    (root / "outside-link").symlink_to(secret)
    diff = "--- a/src.py\n+++ b/src.py\n@@ -1 +1 @@\n-value = 1\n+value = 2\n"
    sandbox = InspectingSandbox()

    result = PatchTester(sandbox=sandbox).apply_patch_and_test(str(root), diff)

    assert sandbox.calls == 2
    assert sandbox.observed_symlink
    assert result.original_code_context["src.py"] == "value = 1\n"
    assert result.modified_code_context["src.py"] == "value = 2\n"
