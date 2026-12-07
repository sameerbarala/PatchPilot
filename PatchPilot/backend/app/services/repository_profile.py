"""Static repository capability detection; never executes repository code."""
import configparser
import os
import tomllib
from dataclasses import asdict, dataclass
from typing import List, Optional


@dataclass
class RepositoryProfile:
    primary_language: str
    package_manager: str
    dependency_files: List[str]
    test_framework: Optional[str]
    test_files_found: int
    instructions_files: List[str]
    ci_workflows: List[str]
    supported: bool
    limitation: Optional[str] = None

    def as_dict(self):
        return asdict(self)


def detect_repository_profile(root: str, github_language: Optional[str] = None) -> RepositoryProfile:
    """Recognize the currently supported Python + pytest sandbox without guesses."""
    root = os.path.realpath(root)
    try:
        entries = set(os.listdir(root))
    except OSError:
        entries = set()

    dependency_files = [
        name for name in (
            "pyproject.toml", "requirements.txt", "requirements-dev.txt",
            "Pipfile", "Pipfile.lock", "poetry.lock", "uv.lock",
            "pdm.lock", "setup.py", "setup.cfg",
        ) if name in entries
    ]
    instructions = [name for name in ("README.md", "CONTRIBUTING.md", "AGENTS.md") if name in entries]
    workflow_dir = os.path.join(root, ".github", "workflows")
    try:
        ci_workflows = sorted(
            os.path.relpath(os.path.join(workflow_dir, name), root)
            for name in os.listdir(workflow_dir)
            if name.endswith((".yml", ".yaml"))
        )
    except OSError:
        ci_workflows = []

    package_manager = "pip"
    if "uv.lock" in entries:
        package_manager = "uv"
    elif "poetry.lock" in entries:
        package_manager = "poetry"
    elif "pdm.lock" in entries:
        package_manager = "pdm"
    elif "Pipfile" in entries:
        package_manager = "pipenv"
    elif "pyproject.toml" in entries:
        package_manager = "pyproject/pip"

    has_python_source = False
    test_files = 0
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {".git", ".venv", "venv", "node_modules", "__pycache__"}]
        for filename in files:
            rel = os.path.relpath(os.path.join(current, filename), root).replace(os.sep, "/")
            if filename.endswith(".py") and not rel.startswith("tests/"):
                has_python_source = True
            if filename.endswith(".py") and (
                rel.startswith("tests/") or filename.startswith("test_") or filename.endswith("_test.py")
            ):
                test_files += 1

    pytest_configured = False
    pyproject_path = os.path.join(root, "pyproject.toml")
    if os.path.isfile(pyproject_path):
        try:
            with open(pyproject_path, "rb") as file:
                config = tomllib.load(file)
            pytest_configured = "pytest" in config.get("tool", {})
        except (OSError, tomllib.TOMLDecodeError):
            pass
    for filename in ("pytest.ini", "tox.ini"):
        if filename in entries:
            pytest_configured = True
    setup_cfg = os.path.join(root, "setup.cfg")
    if os.path.isfile(setup_cfg):
        parser = configparser.ConfigParser()
        try:
            parser.read(setup_cfg, encoding="utf-8")
            pytest_configured = pytest_configured or parser.has_section("tool:pytest")
        except (OSError, configparser.Error):
            pass

    pytest_declared = False
    for filename in ("requirements.txt", "requirements-dev.txt"):
        path = os.path.join(root, filename)
        try:
            with open(path, encoding="utf-8") as file:
                pytest_declared = pytest_declared or any(
                    line.strip().split("[", 1)[0].split("=", 1)[0].split(">", 1)[0].split("<", 1)[0].lower() == "pytest"
                    for line in file if line.strip() and not line.lstrip().startswith("#")
                )
        except OSError:
            pass

    test_framework = "pytest" if pytest_configured or pytest_declared or test_files else None
    language = (github_language or "").strip()
    if not language or language.lower() == "unknown":
        language = "Python" if has_python_source else "Unknown"
    supported = language.lower() == "python" and has_python_source and test_framework == "pytest"
    limitation = None
    if language.lower() != "python" or not has_python_source:
        limitation = f"Unsupported repository language: {language or 'Unknown'}. PatchPilot currently analyzes Python repositories."
    elif test_framework is None:
        limitation = "No pytest configuration or Python test files were detected; this run cannot be verified by the current sandbox."

    return RepositoryProfile(
        primary_language=language,
        package_manager=package_manager,
        dependency_files=dependency_files,
        test_framework=test_framework,
        test_files_found=test_files,
        instructions_files=instructions,
        ci_workflows=ci_workflows,
        supported=supported,
        limitation=limitation,
    )
