from app.services.repository_profile import detect_repository_profile


def test_detects_python_pytest_project_and_repository_guidance(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "app.py").write_text("def run(): pass\n", encoding="utf-8")
    (tmp_path / "tests" / "app_test.py").write_text("def test_run(): pass\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n', encoding="utf-8"
    )
    (tmp_path / "AGENTS.md").write_text("Local instructions", encoding="utf-8")
    workflow = tmp_path / ".github" / "workflows"
    workflow.mkdir(parents=True)
    (workflow / "tests.yml").write_text("name: test", encoding="utf-8")

    profile = detect_repository_profile(str(tmp_path), "Python")

    assert profile.supported
    assert profile.test_framework == "pytest"
    assert profile.dependency_files == ["pyproject.toml"]
    assert profile.instructions_files == ["AGENTS.md"]
    assert profile.ci_workflows == [".github/workflows/tests.yml"]
    assert profile.test_files_found == 1


def test_unsupported_language_is_reported_without_guessing(tmp_path):
    (tmp_path / "index.js").write_text("export default 1", encoding="utf-8")
    profile = detect_repository_profile(str(tmp_path), "JavaScript")
    assert not profile.supported
    assert profile.test_framework is None
    assert "currently analyzes Python" in profile.limitation


def test_python_without_detectable_pytest_is_rejected_clearly(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')", encoding="utf-8")
    profile = detect_repository_profile(str(tmp_path), "Python")
    assert not profile.supported
    assert "No pytest configuration" in profile.limitation


def test_unknown_github_language_falls_back_to_static_python_evidence(tmp_path):
    (tmp_path / "main.py").write_text("def run(): pass", encoding="utf-8")
    (tmp_path / "test_main.py").write_text("def test_run(): pass", encoding="utf-8")
    profile = detect_repository_profile(str(tmp_path), "Unknown")
    assert profile.primary_language == "Python"
    assert profile.supported
