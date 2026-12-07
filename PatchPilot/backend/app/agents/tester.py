"""Tester Agent: Reproduction test generation, test execution, and log condensation."""
import os
import posixpath
import shutil
import tempfile
import time
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field, ValidationError
from app.integrations.llm import LLMClient
from app.integrations.docker import DockerSandbox, TestExecutionResult
from app.agents.prompts import TESTER_PROMPT, TESTER_JSON_SCHEMA


class TesterOutput(BaseModel):
    docker_status: str
    exit_code: Optional[int] = None
    total_tests: int
    passed_tests: int
    failed_tests: int
    skipped_tests: int
    execution_time_ms: int
    reproduction_test_code: Optional[str] = None
    reproduction_test_status: str = "passed"
    condensed_logs: str = ""
    overall_verdict: str = "failed"
    failure_category: str = "unknown"
    new_failed_test_names: list[str] = Field(default_factory=list)
    new_error_test_names: list[str] = Field(default_factory=list)
    test_command: list[str] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    logs_truncated: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    usage_available: bool = False
    llm_calls: int = 0
    model: str = ""
    baseline_summary: Dict[str, Any] = Field(default_factory=dict)
    reproduction_baseline_summary: Dict[str, Any] = Field(default_factory=dict)
    original_code_context: Dict[str, str] = Field(default_factory=dict)
    modified_code_context: Dict[str, str] = Field(default_factory=dict)


class ReproductionTestOutput(BaseModel):
    reproduction_test: str
    test_file_name: str
    rationale: str


class TesterAgent:
    """Agent responsible for reproduction test generation and sandboxed test validation."""

    def __init__(self, sandbox: Optional[DockerSandbox] = None, llm_client: Optional[LLMClient] = None):
        self.sandbox = sandbox or DockerSandbox()
        self.llm = llm_client or LLMClient()

    async def generate_reproduction_test(
        self,
        issue_title: str,
        issue_body: str,
        relevant_code: Dict[str, str]
    ) -> Dict[str, Any]:
        """Generate a reproduction test once per issue."""
        user_prompt = (
            f"GITHUB ISSUE REPORT:\n"
            f"Title: {issue_title}\n\n"
            f"Description:\n{issue_body}\n\n"
            f"RELEVANT CODE:\n"
        )
        for fpath, code in relevant_code.items():
            user_prompt += f"--- {fpath} ---\n{code}\n\n"

        user_prompt += "Write a pytest reproduction test that demonstrates this failure."

        response = await self.llm.generate(
            system_prompt=TESTER_PROMPT,
            user_prompt=user_prompt,
            json_schema=TESTER_JSON_SCHEMA
        )

        if response.parsed_json is None:
            raise ValueError("Tester returned no structured reproduction-test output.")
        try:
            data = ReproductionTestOutput.model_validate(response.parsed_json)
        except ValidationError as exc:
            # Include only validation diagnostics; never dump raw prompts or credentials.
            raise ValueError(f"Tester output failed schema validation: {str(exc)[:1000]}") from None
        return {
            "reproduction_test": data.reproduction_test,
            "test_file_name": data.test_file_name,
            "rationale": data.rationale,
            "prompt_tokens": response.prompt_tokens,
            "completion_tokens": response.completion_tokens,
            "total_tokens": response.total_tokens,
            "llm_calls": response.llm_calls,
            "usage_available": response.usage_available,
            "model": response.model
        }

    def apply_patch_and_test(
        self,
        repo_path: str,
        diff_content: str,
        reproduction_test_code: Optional[str] = None,
        token_usage: Optional[Dict[str, Any]] = None
    ) -> TesterOutput:
        """Apply patch to a clean repository copy and run the pytest suite inside the sandbox."""
        start_time = time.time()

        with tempfile.TemporaryDirectory(prefix="patchpilot-attempt-") as attempt_dir:
            baseline = os.path.join(attempt_dir, "baseline")
            patched = os.path.join(attempt_dir, "patched")
            ignore = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "venv", ".venv", "node_modules")
            # Preserve repository symlinks. Dereferencing a malicious repo link
            # here could copy files from outside the checkout into the sandbox.
            shutil.copytree(repo_path, baseline, ignore=ignore, symlinks=True)
            shutil.copytree(repo_path, patched, ignore=ignore, symlinks=True)
            baseline_suite = self.sandbox.run_tests(baseline)
            reproduction_baseline = {}

            if baseline_suite.docker_status != "completed" or baseline_suite.failure_category in {
                "docker_unavailable", "docker_infrastructure", "execution_timeout",
                "test_report_unavailable", "test_collection_or_runner_error", "test_runner_error", "no_tests", "dependency_failure",
            }:
                return self._stop_for_execution_failure(
                    baseline_suite, start_time, reproduction_test_code, token_usage,
                    baseline_summary=self._summary(baseline_suite),
                )

            repro_file_rel = "tests/test_patchpilot_reproduce.py"
            baseline_repro_valid = False
            if reproduction_test_code:
                repro_path = os.path.join(baseline, repro_file_rel)
                os.makedirs(os.path.dirname(repro_path), exist_ok=True)
                with open(repro_path, "w", encoding="utf-8") as test_file:
                    test_file.write(reproduction_test_code)
                baseline_result = self.sandbox.run_tests(baseline, repro_file_rel)
                reproduction_baseline = {
                    "docker_status": baseline_result.docker_status,
                    "failure_category": baseline_result.failure_category,
                    "exit_code": baseline_result.exit_code,
                    "test_command": baseline_result.test_command,
                    "total_tests": baseline_result.total_tests,
                    "passed_tests": baseline_result.passed_tests,
                    "failed_tests": baseline_result.failed_tests,
                    "failed_test_names": baseline_result.failed_test_names,
                    "error_tests": baseline_result.error_tests,
                    "error_test_names": baseline_result.error_test_names,
                    "skipped_tests": baseline_result.skipped_tests,
                    "stdout": baseline_result.stdout,
                    "stderr": baseline_result.stderr,
                    "logs_truncated": baseline_result.logs_truncated,
                    "condensed_logs": baseline_result.condensed_logs,
                }
                baseline_repro_valid = (
                    self._is_valid_reproduction_baseline(baseline_result)
                )
                if baseline_result.docker_status != "completed" or baseline_result.failure_category in {
                    "docker_unavailable", "docker_infrastructure", "execution_timeout",
                    "test_report_unavailable", "test_collection_or_runner_error", "test_runner_error", "no_tests", "dependency_failure",
                }:
                    return self._stop_for_execution_failure(
                        baseline_result, start_time, reproduction_test_code, token_usage,
                        baseline_summary=self._summary(baseline_suite),
                        reproduction_baseline_summary=reproduction_baseline,
                    )
                if not baseline_repro_valid:
                    print(
                        "[Tester] Warning: generated reproduction test did not demonstrate the reported bug "
                        "cleanly; it will be discarded and will not affect the candidate verdict."
                    )

            try:
                self._apply_diff_to_repo(patched, diff_content)
            except ValueError as exc:
                duration = int((time.time() - start_time) * 1000)
                return TesterOutput(
                    docker_status="patch_rejected",
                    total_tests=0,
                    passed_tests=0,
                    failed_tests=0,
                    skipped_tests=0,
                    execution_time_ms=duration,
                    reproduction_test_code=reproduction_test_code,
                    reproduction_test_status="not_run",
                    condensed_logs=str(exc)[:2000],
                    overall_verdict="failed",
                    prompt_tokens=(token_usage or {}).get("prompt_tokens", 0),
                    completion_tokens=(token_usage or {}).get("completion_tokens", 0),
                    total_tokens=(token_usage or {}).get("total_tokens", 0),
                    usage_available=(token_usage or {}).get("usage_available", False),
                    llm_calls=(token_usage or {}).get("llm_calls", 0),
                    model=(token_usage or {}).get("model", ""),
                    baseline_summary={
                        "docker_status": baseline_suite.docker_status,
                        "total_tests": baseline_suite.total_tests,
                        "passed_tests": baseline_suite.passed_tests,
                        "failed_tests": baseline_suite.failed_tests,
                        "failed_test_names": baseline_suite.failed_test_names,
                        "condensed_logs": baseline_suite.condensed_logs,
                    },
                    reproduction_baseline_summary=reproduction_baseline,
                )
            if reproduction_test_code and baseline_repro_valid:
                os.makedirs(os.path.join(patched, "tests"), exist_ok=True)
                with open(os.path.join(patched, repro_file_rel), "w", encoding="utf-8") as test_file:
                    test_file.write(reproduction_test_code)
            elif os.path.exists(os.path.join(patched, repro_file_rel)):
                os.remove(os.path.join(patched, repro_file_rel))

            res: TestExecutionResult = self.sandbox.run_tests(patched)
            original_context, modified_context = self._capture_patch_context(
                repo_path, patched, diff_content
            )

        duration = int((time.time() - start_time) * 1000)
        baseline_failures = set(baseline_suite.failed_test_names)
        baseline_errors = set(baseline_suite.error_test_names)
        new_failures = set(res.failed_test_names) - baseline_failures
        new_errors = set(res.error_test_names) - baseline_errors
        unexplained_failure = res.failed_tests > len(res.failed_test_names)
        infrastructure_or_setup_failure = res.failure_category in {
            "docker_unavailable", "docker_infrastructure", "execution_timeout",
            "test_report_unavailable", "test_collection_or_runner_error", "no_tests",
        }
        candidate_comparable = (
            res.docker_status == "completed"
            and baseline_suite.docker_status == "completed"
            and res.total_tests > 0
            and not infrastructure_or_setup_failure
        )
        tests_passed = candidate_comparable and not new_failures and not new_errors and not unexplained_failure
        overall_verdict = "passed" if tests_passed else "failed"
        failure_category = (
            "none" if tests_passed else
            res.failure_category if not candidate_comparable else
            "test_regression"
        )

        if not reproduction_test_code:
            reproduction_status = "not_run"
        elif not baseline_repro_valid:
            reproduction_status = "invalid"
        elif res.docker_status == "completed" and not any(
            "test_patchpilot_reproduce.py" in name for name in res.failed_test_names
        ):
            reproduction_status = "passed"
        else:
            reproduction_status = "failed"

        return TesterOutput(
            docker_status="timeout" if res.timed_out else res.docker_status,
            exit_code=res.exit_code,
            total_tests=res.total_tests,
            passed_tests=res.passed_tests,
            failed_tests=res.failed_tests,
            skipped_tests=res.skipped_tests,
            execution_time_ms=duration,
            reproduction_test_code=reproduction_test_code,
            reproduction_test_status=reproduction_status,
            condensed_logs=(
                ("Warning: generated reproduction test was invalid and discarded.\n" if reproduction_test_code and not baseline_repro_valid else "")
                + (res.condensed_logs or res.stdout[:500])
            ),
            overall_verdict=overall_verdict,
            failure_category=failure_category,
            new_failed_test_names=sorted(new_failures),
            new_error_test_names=sorted(new_errors),
            test_command=res.test_command,
            stdout=res.stdout,
            stderr=res.stderr,
            logs_truncated=res.logs_truncated,
            prompt_tokens=(token_usage or {}).get("prompt_tokens", 0),
            completion_tokens=(token_usage or {}).get("completion_tokens", 0),
            total_tokens=(token_usage or {}).get("total_tokens", 0),
            usage_available=(token_usage or {}).get("usage_available", False),
            llm_calls=(token_usage or {}).get("llm_calls", 0),
            model=(token_usage or {}).get("model", ""),
            baseline_summary={
                "docker_status": baseline_suite.docker_status,
                "failure_category": baseline_suite.failure_category,
                "exit_code": baseline_suite.exit_code,
                "test_command": baseline_suite.test_command,
                "total_tests": baseline_suite.total_tests,
                "passed_tests": baseline_suite.passed_tests,
                "failed_tests": baseline_suite.failed_tests,
                "failed_test_names": baseline_suite.failed_test_names,
                "error_tests": baseline_suite.error_tests,
                "error_test_names": baseline_suite.error_test_names,
                "skipped_tests": baseline_suite.skipped_tests,
                "xfailed_tests": baseline_suite.xfailed_tests,
                "stdout": baseline_suite.stdout,
                "stderr": baseline_suite.stderr,
                "logs_truncated": baseline_suite.logs_truncated,
                "condensed_logs": baseline_suite.condensed_logs
            },
            reproduction_baseline_summary=reproduction_baseline,
            original_code_context=original_context,
            modified_code_context=modified_context,
        )

    @staticmethod
    def _summary(result: TestExecutionResult) -> Dict[str, Any]:
        return {
            "docker_status": result.docker_status,
            "failure_category": result.failure_category,
            "exit_code": result.exit_code,
            "test_command": result.test_command,
            "total_tests": result.total_tests,
            "passed_tests": result.passed_tests,
            "failed_tests": result.failed_tests,
            "failed_test_names": result.failed_test_names,
            "error_tests": result.error_tests,
            "error_test_names": result.error_test_names,
            "skipped_tests": result.skipped_tests,
            "xfailed_tests": result.xfailed_tests,
            "execution_time_ms": result.execution_time_ms,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "condensed_logs": result.condensed_logs,
            "logs_truncated": result.logs_truncated,
        }

    @staticmethod
    def _stop_for_execution_failure(
        result: TestExecutionResult,
        start_time: float,
        reproduction_test_code: Optional[str],
        token_usage: Optional[Dict[str, Any]],
        baseline_summary: Optional[Dict[str, Any]] = None,
        reproduction_baseline_summary: Optional[Dict[str, Any]] = None,
    ) -> TesterOutput:
        return TesterOutput(
            docker_status=result.docker_status,
            exit_code=result.exit_code,
            total_tests=result.total_tests,
            passed_tests=result.passed_tests,
            failed_tests=result.failed_tests,
            skipped_tests=result.skipped_tests,
            execution_time_ms=int((time.time() - start_time) * 1000),
            reproduction_test_code=reproduction_test_code,
            reproduction_test_status="not_run",
            condensed_logs=result.condensed_logs or result.stderr or result.stdout,
            overall_verdict="error",
            failure_category=result.failure_category,
            test_command=result.test_command,
            stdout=result.stdout,
            stderr=result.stderr,
            logs_truncated=result.logs_truncated,
            prompt_tokens=(token_usage or {}).get("prompt_tokens", 0),
            completion_tokens=(token_usage or {}).get("completion_tokens", 0),
            total_tokens=(token_usage or {}).get("total_tokens", 0),
            usage_available=(token_usage or {}).get("usage_available", False),
            llm_calls=(token_usage or {}).get("llm_calls", 0),
            model=(token_usage or {}).get("model", ""),
            baseline_summary=baseline_summary or {},
            reproduction_baseline_summary=reproduction_baseline_summary or {},
        )

    @staticmethod
    def _is_valid_reproduction_baseline(result: TestExecutionResult) -> bool:
        """Trust only an executed reproduction with structured pytest failures."""
        return (
            result.exit_code != 0
            and result.docker_status == "completed"
            and result.total_tests > 0
            and result.failure_category == "test_failures"
            and result.failed_tests > 0
            and result.error_tests == 0
        )

    @staticmethod
    def _capture_patch_context(original_root: str, patched_root: str, diff: str):
        """Capture bounded source context for an evidence-based independent review."""
        original: Dict[str, str] = {}
        modified: Dict[str, str] = {}
        paths = []
        for line in diff.splitlines():
            if not line.startswith("+++ b/"):
                continue
            path = line[6:].split("\t", 1)[0]
            normalized = posixpath.normpath(path)
            if normalized == ".." or normalized.startswith("../") or normalized.startswith("/"):
                continue
            if normalized not in paths:
                paths.append(normalized)
        for rel_path in paths[:5]:
            for root, target in ((original_root, original), (patched_root, modified)):
                full_path = os.path.realpath(os.path.join(root, rel_path))
                safe_root = os.path.realpath(root)
                if not full_path.startswith(safe_root + os.sep) or not os.path.isfile(full_path):
                    continue
                try:
                    with open(full_path, "r", encoding="utf-8") as source:
                        content = source.read(8001)
                        target[rel_path] = (
                            content[:8000] + "\n[context truncated]"
                            if len(content) > 8000 else content
                        )
                except (OSError, UnicodeError):
                    continue
        return original, modified

    def _apply_diff_to_repo(self, repo_path: str, diff_content: str):
        """Apply a unified diff safely inside the repo workspace."""
        import subprocess
        patch_file = os.path.join(repo_path, "patch.diff")
        with open(patch_file, "w", encoding="utf-8") as f:
            f.write(diff_content)

        check = subprocess.run(["git", "apply", "--check", "--unidiff-zero", patch_file], cwd=repo_path, capture_output=True, text=True, timeout=10)
        if check.returncode:
            raise ValueError(f"Generated diff does not apply cleanly: {check.stderr.strip()}")
        subprocess.run(["git", "apply", "--unidiff-zero", patch_file], cwd=repo_path, check=True, timeout=10)
        os.remove(patch_file)

