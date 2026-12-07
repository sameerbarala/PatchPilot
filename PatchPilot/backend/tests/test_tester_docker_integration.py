"""End-to-end patch/reproduction verification in the configured Docker sandbox."""
from pathlib import Path

import pytest

from app.agents.tester import TesterAgent as PatchTester
from app.integrations.docker import DockerSandbox


def test_candidate_patch_fixes_reproduction_inside_docker(tmp_path):
    sandbox = DockerSandbox()
    if not sandbox.is_available():
        pytest.skip("Docker daemon and patchpilot-sandbox image are required")

    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "calc.py").write_text(
        "def average(values):\n    return sum(values) / len(values)\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_average.py").write_text(
        "from src.calc import average\n\n"
        "def test_average_of_values():\n    assert average([1, 3]) == 2\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_preexisting.py").write_text(
        "def test_known_baseline_failure():\n    assert 1 == 2\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_network_policy.py").write_text(
        "import socket\nimport pytest\n\n"
        "def test_outbound_network_is_disabled():\n"
        "    connection = socket.socket()\n"
        "    connection.settimeout(0.5)\n"
        "    with pytest.raises(OSError):\n"
        "        connection.connect((\"1.1.1.1\", 53))\n",
        encoding="utf-8",
    )
    patch = (
        "--- a/src/calc.py\n"
        "+++ b/src/calc.py\n"
        "@@ -1,2 +1,4 @@\n"
        " def average(values):\n"
        "+    if not values:\n"
        "+        raise ValueError(\"values must not be empty\")\n"
        "     return sum(values) / len(values)\n"
    )
    reproduction = (
        "import pytest\n"
        "from src.calc import average\n\n"
        "def test_empty_average_raises_value_error():\n"
        "    with pytest.raises(ValueError):\n"
        "        average([])\n"
    )

    result = PatchTester(sandbox=sandbox).apply_patch_and_test(
        str(tmp_path), patch, reproduction
    )
    assert result.docker_status == "completed", result.model_dump()
    assert result.baseline_summary["failed_tests"] == 1
    assert result.reproduction_baseline_summary["failed_tests"] == 1, result.reproduction_baseline_summary
    assert result.reproduction_test_status == "passed"
    assert result.passed_tests == 3
    assert result.failed_tests == 1
    assert result.overall_verdict == "passed"
