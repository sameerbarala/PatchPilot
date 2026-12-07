"""Docker-only execution for untrusted repository tests."""
import os
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple, Any

from pydantic import BaseModel, Field

from app.core.config import settings

MAX_CAPTURED_LOG_BYTES = 500_000


def _bounded_log(value: str) -> str:
    """Bound persisted command output while preserving its final summary."""
    encoded = value.encode("utf-8", errors="replace")
    if len(encoded) <= MAX_CAPTURED_LOG_BYTES:
        return value
    return "[earlier output truncated]\n" + encoded[-MAX_CAPTURED_LOG_BYTES:].decode("utf-8", errors="replace")


def _safe_exception_message(exc: Exception) -> str:
    message = f"{type(exc).__name__}: {exc}"
    for secret in (settings.GITHUB_TOKEN, settings.GEMINI_API_KEY):
        if secret:
            message = message.replace(secret, "[redacted]")
    return message[:1500]


def _redact_configured_secrets(value: str) -> str:
    for secret in (settings.GITHUB_TOKEN, settings.GEMINI_API_KEY):
        if secret:
            value = value.replace(secret, "[redacted]")
    return value


class TestExecutionResult(BaseModel):
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    execution_time_ms: int = 0
    timed_out: bool = False
    passed_tests: int = 0
    failed_tests: int = 0
    skipped_tests: int = 0
    error_tests: int = 0
    xfailed_tests: int = 0
    total_tests: int = 0
    failed_test_names: List[str] = Field(default_factory=list)
    error_test_names: List[str] = Field(default_factory=list)
    condensed_logs: str = ""
    reproduction_status: str = "not_run"
    docker_status: str = "unavailable"
    failure_category: str = "unknown"
    test_command: List[str] = Field(default_factory=list)
    logs_truncated: bool = False


class DockerSandbox:
    """Run repository tests with network and host credentials unavailable."""

    def __init__(self):
        self._docker_client = None
        self._init_docker()

    def _init_docker(self):
        try:
            import docker

            docker_host = os.environ.get("DOCKER_HOST")
            if not docker_host and shutil.which("docker"):
                context = subprocess.run(
                    ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
                    capture_output=True, text=True, timeout=5, check=True,
                )
                docker_host = context.stdout.strip()
            self._docker_client = (
                docker.DockerClient(base_url=docker_host) if docker_host else docker.from_env()
            )
            self._docker_client.ping()
        except Exception:
            # Do not print exception text: Docker transports may include host paths.
            self._docker_client = None

    def is_available(self) -> bool:
        if self._docker_client is None:
            return False
        try:
            self._docker_client.images.get(settings.SANDBOX_IMAGE)
            return True
        except Exception:
            return False

    def run_tests(
        self,
        repo_path: str,
        test_file: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> TestExecutionResult:
        """Run pytest in a fresh workspace; never fall back to host execution."""
        started = time.monotonic()
        timeout_seconds = timeout or settings.DOCKER_TIMEOUT
        if not self.is_available():
            return TestExecutionResult(
                exit_code=125,
                stderr="Docker daemon or configured sandbox image is unavailable; refusing to execute repository code on the host.",
                execution_time_ms=int((time.monotonic() - started) * 1000),
                condensed_logs="Docker daemon or configured sandbox image is unavailable; refusing to execute repository code on the host.",
                docker_status="unavailable",
                failure_category="docker_unavailable",
            )
        return self._run_in_docker(repo_path, test_file, timeout_seconds, started)

    def _run_in_docker(
        self, repo_path: str, test_file: Optional[str], timeout: int, started: float
    ) -> TestExecutionResult:
        temp_root = tempfile.mkdtemp(prefix="patchpilot-test-")
        workspace = os.path.join(temp_root, "workspace")
        report_path = os.path.join(workspace, ".patchpilot-junit.xml")
        command = ["pytest"]
        if test_file:
            command.append(test_file)
        command.extend([
            "--tb=short", "-q", "-p", "no:cacheprovider",
            "--override-ini=addopts=", "--junitxml=/workspace/.patchpilot-junit.xml",
        ])
        container = None
        try:
            shutil.copytree(
                repo_path,
                workspace,
                symlinks=True,
                ignore=shutil.ignore_patterns(
                    ".git", "__pycache__", ".pytest_cache", "venv", ".venv", "node_modules"
                ),
            )
            for root, _, files in os.walk(workspace):
                os.chmod(root, 0o777)
                for name in files:
                    path = os.path.join(root, name)
                    if not os.path.islink(path):
                        os.chmod(path, 0o666)

            container = self._docker_client.containers.run(
                image=settings.SANDBOX_IMAGE,
                command=command,
                working_dir="/workspace",
                volumes={workspace: {"bind": "/workspace", "mode": "rw"}},
                network_mode="none",
                mem_limit=settings.DOCKER_MEM_LIMIT,
                nano_cpus=int(settings.DOCKER_CPU_LIMIT * 1e9),
                pids_limit=64,
                user="sandbox",
                read_only=True,
                tmpfs={"/tmp": "rw,noexec,nosuid,size=64m"},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                environment={
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                    "PYTHONPATH": "/workspace",
                },
                detach=True,
                remove=False,
            )
            try:
                result = container.wait(timeout=timeout)
                exit_code = int(result.get("StatusCode", 1))
                stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
                stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")
            except Exception as exc:
                elapsed = time.monotonic() - started
                if type(exc).__name__ in {"ReadTimeout", "ReadTimeoutError", "Timeout"}:
                    try:
                        container.kill()
                    except Exception:
                        pass
                    return TestExecutionResult(
                        exit_code=124,
                        stderr=f"Test execution exceeded the {timeout}s timeout.",
                        execution_time_ms=int(elapsed * 1000),
                        timed_out=True,
                        condensed_logs=f"Test execution exceeded the {timeout}s timeout.",
                        docker_status="timeout",
                        failure_category="execution_timeout",
                        test_command=command,
                    )
                return TestExecutionResult(
                    exit_code=125,
                    stderr=f"Docker wait/log collection failed: {_safe_exception_message(exc)}",
                    execution_time_ms=int(elapsed * 1000),
                    condensed_logs=f"Docker wait/log collection failed: {_safe_exception_message(exc)}",
                    docker_status="error",
                    failure_category="docker_infrastructure",
                    test_command=command,
                )
            finally:
                try:
                    container.remove(force=True)
                except Exception:
                    pass

            elapsed_ms = int((time.monotonic() - started) * 1000)
            return self._parse_pytest_output(
                exit_code, stdout, stderr, elapsed_ms, False, "completed",
                junit_path=report_path, test_command=command,
            )
        except Exception as exc:
            message = f"Docker execution failed: {_safe_exception_message(exc)}"
            return TestExecutionResult(
                exit_code=125,
                stderr=message,
                execution_time_ms=int((time.monotonic() - started) * 1000),
                condensed_logs=message,
                docker_status="error",
                failure_category="docker_infrastructure",
                test_command=command,
            )
        finally:
            shutil.rmtree(temp_root, ignore_errors=True)

    @staticmethod
    def _parse_pytest_output(
        exit_code: int,
        stdout: str,
        stderr: str,
        duration: int,
        timed_out: bool,
        docker_status: str,
        junit_path: Optional[str] = None,
        test_command: Optional[List[str]] = None,
    ) -> TestExecutionResult:
        """Classify pytest from process status and JUnit XML, not log keywords."""
        report = DockerSandbox._read_junit_report(junit_path)
        if report is None:
            category = "no_tests" if exit_code == 5 else "test_report_unavailable"
            safe_stdout = _redact_configured_secrets(stdout)
            safe_stderr = _redact_configured_secrets(stderr)
            bounded_stdout = _bounded_log(safe_stdout)
            bounded_stderr = _bounded_log(safe_stderr)
            return TestExecutionResult(
                exit_code=exit_code,
                stdout=bounded_stdout,
                stderr=bounded_stderr,
                execution_time_ms=duration,
                timed_out=timed_out,
                condensed_logs=(safe_stderr + "\n" + safe_stdout)[-12000:],
                docker_status="error" if category != "no_tests" else docker_status,
                failure_category=category,
                test_command=test_command or [],
                logs_truncated=bounded_stdout != safe_stdout or bounded_stderr != safe_stderr,
            )

        (total, passed, failed, skipped, errors, xfailed,
         failed_names, error_names, details) = report
        safe_stdout = _redact_configured_secrets(stdout)
        safe_stderr = _redact_configured_secrets(stderr)
        details = [_redact_configured_secrets(detail) for detail in details]
        bounded_stdout = _bounded_log(safe_stdout)
        bounded_stderr = _bounded_log(safe_stderr)
        if total == 0 and exit_code == 5:
            category = "no_tests"
        elif errors and any(
            marker in "\n".join(details).lower()
            for marker in ("modulenotfounderror", "no module named", "cannot import name")
        ):
            # This is sourced only from JUnit <error> records. Exception words in
            # arbitrary stdout/stderr do not affect the classification.
            category = "dependency_failure"
        elif errors:
            category = "test_execution_error"
        elif failed:
            category = "test_failures"
        elif exit_code != 0:
            category = "test_collection_or_runner_error" if total == 0 else "test_runner_error"
        else:
            category = "none"

        logs = "\n".join(details)
        if not logs and (safe_stderr or safe_stdout) and category != "none":
            logs = (safe_stderr + "\n" + safe_stdout)[-12000:]
        return TestExecutionResult(
            exit_code=exit_code,
            stdout=bounded_stdout,
            stderr=bounded_stderr,
            execution_time_ms=duration,
            timed_out=timed_out,
            passed_tests=passed,
            failed_tests=failed,
            skipped_tests=skipped,
            error_tests=errors,
            xfailed_tests=xfailed,
            total_tests=total,
            failed_test_names=failed_names,
            error_test_names=error_names,
            condensed_logs=logs[-12000:],
            reproduction_status="passed" if category == "none" else "failed",
            docker_status=docker_status,
            failure_category=category,
            test_command=test_command or [],
            logs_truncated=bounded_stdout != safe_stdout or bounded_stderr != safe_stderr,
        )

    @staticmethod
    def _read_junit_report(path: Optional[str]) -> Optional[Tuple[Any, ...]]:
        """Return counts and actionable test details parsed from JUnit XML."""
        if not path or not os.path.isfile(path):
            return None
        try:
            root = ET.parse(path).getroot()
        except (ET.ParseError, OSError):
            return None
        cases = root.findall(".//testcase")
        total = len(cases)
        passed = failed = skipped = errors = xfailed = 0
        failed_names: List[str] = []
        error_names: List[str] = []
        details: List[str] = []
        for case in cases:
            name = case.attrib.get("name", "<unnamed>")
            classname = case.attrib.get("classname")
            node_id = f"{classname}::{name}" if classname else name
            failure = case.find("failure")
            error = case.find("error")
            skipped_node = case.find("skipped")
            if failure is not None:
                failed += 1
                failed_names.append(node_id)
                details.append(
                    f"FAILED {node_id}: {failure.attrib.get('message', '')}\n{(failure.text or '').strip()}".strip()
                )
            elif error is not None:
                errors += 1
                error_names.append(node_id)
                details.append(
                    f"ERROR {node_id}: {error.attrib.get('message', '')}\n{(error.text or '').strip()}".strip()
                )
            elif skipped_node is not None:
                skipped += 1
                skipped_message = skipped_node.attrib.get("message", "").lower()
                if "xfail" in skipped_message or "expected failure" in skipped_message:
                    xfailed += 1
            else:
                passed += 1
        return total, passed, failed, skipped, errors, xfailed, failed_names, error_names, details
