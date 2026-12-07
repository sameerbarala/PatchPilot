"""Tests for patch validation, mechanical constraints, and test-file protection."""
import pytest
from app.agents.coder import CoderAgent


def test_valid_patch_passes():
    coder = CoderAgent()
    valid_diff = (
        "--- a/src/calculator.py\n"
        "+++ b/src/calculator.py\n"
        "@@ -10 +10,3 @@ def calculate_average(items):\n"
        "-    return sum(items) / len(items)\n"
        "+    if not items:\n"
        "+        raise ValueError('Empty')\n"
        "+    return sum(items) / len(items)\n"
    )
    is_valid, err = coder._validate_patch(valid_diff, ["src/calculator.py"])
    assert is_valid is True
    assert err is None


def test_diff_headers_are_authoritative_when_model_file_metadata_differs():
    coder = CoderAgent()
    diff = (
        "--- a/src/calculator.py\n"
        "+++ b/src/calculator.py\n"
        "@@ -1 +1 @@\n"
        "-return a + b\n"
        "+return a - b\n"
    )

    valid, error = coder._validate_patch(diff, ["./calculator.py", "README.md"])

    assert valid is True
    assert error is None
    assert coder._paths_from_diff(diff) == ["src/calculator.py"]


def test_normalize_bare_file_headers_for_git_apply(tmp_path):
    import subprocess

    source = tmp_path / "calculator.py"
    source.write_text("def subtract(a, b):\n    return a + b\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "calculator.py"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=PatchPilot Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"],
        cwd=tmp_path,
        check=True,
    )
    bare_diff = (
        "--- calculator.py\n+++ calculator.py\n@@ -1,2 +1,2 @@\n"
        " def subtract(a, b):\n-    return a + b\n+    return a - b\n"
    )

    normalized = CoderAgent._normalize_file_headers(bare_diff)

    assert normalized.startswith("--- a/calculator.py\n+++ b/calculator.py\n")
    assert CoderAgent()._validate_patch(normalized, [], repo_path=str(tmp_path)) == (True, None)


def test_normalize_new_file_header_without_git_prefix():
    diff = "--- /dev/null\n+++ new_module.py\n@@ -0,0 +1 @@\n+VALUE = 1\n"

    normalized = CoderAgent._normalize_file_headers(diff)

    assert normalized.startswith("--- /dev/null\n+++ b/new_module.py\n")


def test_failed_patch_feedback_includes_actual_source_context(tmp_path):
    source = tmp_path / "README.md"
    source.write_text("first\nsecond\nthird\nfourth\nfifth\n", encoding="utf-8")

    context = CoderAgent._failure_source_context(
        "error: patch failed: README.md:3\nerror: README.md: patch does not apply",
        str(tmp_path),
    )

    assert "Actual repository context from README.md, lines 1-5" in context
    assert "3: third" in context


def test_failed_patch_feedback_aligns_context_when_hunk_line_number_is_stale(tmp_path):
    source = tmp_path / "cli.py"
    source.write_text(
        "def unrelated():\n    return None\n\n"
        "def build_parser():\n"
        "    parser.add_argument('--version', action='version')\n"
        "    parser.add_argument(\n        '-v',\n        '--verbose',\n    )\n",
        encoding="utf-8",
    )
    diff = (
        "--- a/cli.py\n+++ b/cli.py\n@@ -208,5 +208,6 @@\n"
        " def build_parser():\n"
        "     parser.add_argument(\n"
        "         '--version', action='version'\n"
        "     )\n"
        "     parser.add_argument(\n"
        "+        '--config',\n"
        "         '-v',\n"
        "         '--verbose',\n"
        "     )\n"
    )

    context = CoderAgent._failure_source_context(
        "error: patch failed: cli.py:208", str(tmp_path), diff
    )

    assert "aligned to the failed hunk" in context
    assert "def build_parser():" in context
    assert "def unrelated():" not in context


def test_reanchor_hunk_to_unique_exact_source_context(tmp_path):
    source = tmp_path / "module.py"
    source.write_text("def first():\n    return 1\n\n\ndef target():\n    return 2\n", encoding="utf-8")
    diff = (
        "--- a/module.py\n+++ b/module.py\n@@ -90,2 +90,2 @@\n"
        " def target():\n-    return 2\n+    return 3\n"
    )

    corrected = CoderAgent._reanchor_hunks(diff, str(tmp_path))

    assert "-    return 2" in corrected
    assert CoderAgent()._validate_patch(corrected, [], repo_path=str(tmp_path)) == (True, None)


def test_rebuilds_changed_lines_when_model_context_has_extra_blank_lines(tmp_path):
    source = tmp_path / "module.py"
    source.write_text("def first():\n    return 1\n\ndef target():\n    return 2\n", encoding="utf-8")
    diff = (
        "--- a/module.py\n+++ b/module.py\n@@ -80,5 +80,5 @@\n"
        "     return 1\n\n\n-def target():\n+def target(value=3):\n"
    )

    corrected = CoderAgent._reanchor_hunks(diff, str(tmp_path))

    assert "-def target():" in corrected
    assert CoderAgent()._validate_patch(corrected, [], repo_path=str(tmp_path)) == (True, None)


def test_reanchor_does_not_move_edit_into_unrelated_function(tmp_path):
    (tmp_path / "calculator.py").write_text(
        "def add(a, b):\n    return a + b\n\n\ndef subtract(a, b):\n    return a - b\n",
        encoding="utf-8",
    )
    diff = (
        "--- a/calculator.py\n+++ b/calculator.py\n@@ -5,2 +5,2 @@\n"
        " def subtract(a, b):\n-    return a + b\n+    return a - b\n"
    )

    assert CoderAgent._reanchor_hunks(diff, str(tmp_path)) == diff
    valid, _ = CoderAgent()._validate_patch(diff, [], repo_path=str(tmp_path))
    assert not valid


def test_rebuild_readme_addition_at_actual_end_of_file(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("# Project\n\n## Contributors\nThanks.", encoding="utf-8")
    diff = (
        "--- a/README.md\n+++ b/README.md\n@@ -40,3 +40,7 @@\n"
        " ## Development\n"
        " Tests use pytest.\n"
        "\n"
        "+## Configuration\n"
        "+\n"
        "+Defaults live in `~/.fixit.json`.\n"
        "+\n"
    )

    corrected = CoderAgent._append_readme_additions(diff, str(tmp_path))
    corrected = CoderAgent._reanchor_hunks(corrected, str(tmp_path))
    corrected = CoderAgent._correct_hunk_counts(corrected)

    assert "## Development" not in corrected
    assert "## Contributors" in corrected
    assert "+Defaults live in `~/.fixit.json`." in corrected
    assert CoderAgent()._validate_patch(corrected, [], repo_path=str(tmp_path)) == (True, None)


def test_forbid_modifying_test_files():
    coder = CoderAgent()
    # Coder tries to modify tests/test_calculator.py
    tampered_diff = (
        "--- a/tests/test_calculator.py\n"
        "+++ b/tests/test_calculator.py\n"
        "@@ -1,3 +1,3 @@\n"
        "-def test_divide():\n"
        "+def test_pass():\n"
    )
    is_valid, err = coder._validate_patch(tampered_diff, ["tests/test_calculator.py"])
    assert is_valid is False
    assert "Existing tests are strictly protected" in err


def test_reject_empty_diff():
    coder = CoderAgent()
    is_valid, err = coder._validate_patch("   \n", [])
    assert is_valid is False
    assert "empty" in err


def test_reject_hunk_with_inaccurate_line_counts():
    coder = CoderAgent()
    diff = "--- a/src/module.py\n+++ b/src/module.py\n@@ -1,3 +1,4 @@\n-old\n+new\n"
    valid, error = coder._validate_patch(diff, ["src/module.py"])
    assert valid is False
    assert "hunk line counts do not match" in error


def test_recalculate_hunk_line_counts_from_patch_body():
    coder = CoderAgent()
    diff = "--- a/src/module.py\n+++ b/src/module.py\n@@ -1,3 +1,4 @@\n-old\n+new\n"
    corrected = coder._correct_hunk_counts(diff)
    assert "@@ -1,1 +1,1 @@" in corrected
    assert coder._validate_patch(corrected, ["src/module.py"]) == (True, None)


def test_patch_normalizer_terminates_diff_with_newline():
    coder = CoderAgent()
    diff = "--- a/src/module.py\n+++ b/src/module.py\n@@ -1 +1 @@\n-old\n+new"
    corrected = coder._correct_hunk_counts(diff)
    assert corrected.endswith("\n")


def test_reject_diff_with_missing_source_context(tmp_path):
    import subprocess

    source = tmp_path / "cli.py"
    source.write_text(
        "logging.basicConfig(\n    force=True,\n)\nif args.command is not None:\n    run()\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "cli.py"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=PatchPilot Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"],
        cwd=tmp_path,
        check=True,
    )
    malformed_context = (
        "--- a/cli.py\n+++ b/cli.py\n@@ -1,3 +1,5 @@\n"
        " logging.basicConfig(\n    force=True,\n"
        "+    if args.command is None:\n+        return 2\n"
        " if args.command is not None:\n"
    )
    valid, error = CoderAgent()._validate_patch(malformed_context, ["cli.py"], str(tmp_path))
    assert valid is False
    assert "exact source context" in error


def test_reanchors_unique_single_character_context_typo(tmp_path):
    import subprocess

    source = tmp_path / "cli.py"
    source.write_text(
        "def build_parser():\n"
        "    \"\"\"Build the argument parser.\n\n"
        "    Example:\n"
        "        parser = build_parser()\n"
        '        args = parser.parse_args(["wc", "hello world"])\n'
        '        assert args.command == "wc"\n'
        "    \"\"\"\n"
        "    parser = argparse.ArgumentParser(\n"
        '        prog="fixit",\n'
        "    )\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "cli.py"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=PatchPilot Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"],
        cwd=tmp_path,
        check=True,
    )
    malformed_diff = (
        "--- a/cli.py\n+++ b/cli.py\n@@ -1,10 +1,12 @@\n"
        " def build_parser():\n"
        '     """Build the argument parser.\n'
        "\n"
        "     Example:\n"
        "         parser = build_parser()\n"
        '         args = parser.parse_args(["wc", "hello world"])\n'
        '         assert args.command == "wc"\n'
        '     ""+\n'
        "+    if config_error:\n"
        "+        raise ValueError(config_error)\n"
        "     parser = argparse.ArgumentParser(\n"
        '         prog="fixit",\n'
        "     )\n"
    )

    corrected = CoderAgent._reanchor_hunks(malformed_diff, str(tmp_path))

    assert '     """\n+    if config_error:' in corrected
    assert CoderAgent()._validate_patch(corrected, [], str(tmp_path)) == (True, None)


def test_new_file_hunk_stops_before_following_file_header(tmp_path):
    import subprocess

    (tmp_path / "cli.py").write_text("DEFAULT_LENGTH = 12\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "cli.py"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=PatchPilot Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"],
        cwd=tmp_path,
        check=True,
    )
    diff = (
        "--- /dev/null\n+++ b/config.py\n@@ -0,1 +1,2 @@\n"
        "+DEFAULT_LENGTH = 12\n+USE_SYMBOLS = False\n"
        "--- a/cli.py\n+++ b/cli.py\n@@ -1 +1,2 @@\n"
        " DEFAULT_LENGTH = 12\n+CONFIGURED_LENGTH = DEFAULT_LENGTH\n"
    )

    corrected = CoderAgent._correct_hunk_counts(diff)

    assert "@@ -0,0 +1,2 @@" in corrected
    assert CoderAgent()._validate_patch(
        corrected, ["config.py", "cli.py"], repo_path=str(tmp_path)
    ) == (True, None)


def test_reject_unprefixed_lines_in_new_file_hunk():
    diff = (
        "--- /dev/null\n+++ b/config.py\n@@ -0,1 +1,2 @@\n"
        "+import json\n"
        "arguments and parsing for configuration files.\n"
    )

    corrected = CoderAgent._correct_hunk_counts(diff)
    valid, error = CoderAgent()._validate_patch(corrected, ["config.py"])

    assert "@@ -0,0 +1,1 @@" in corrected
    assert valid is False
    assert "Malformed unified diff line" in error


def test_allow_a_new_test_file_without_changing_existing_tests(tmp_path):
    import subprocess

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_existing.py").write_text("def test_existing():\n    assert True\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "tests/test_existing.py"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=PatchPilot Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"],
        cwd=tmp_path,
        check=True,
    )
    diff = "--- /dev/null\n+++ b/tests/test_config.py\n@@ -0,1 +1,1 @@\n+def test_config(): pass\n"

    corrected = CoderAgent._correct_hunk_counts(diff)

    assert CoderAgent()._validate_patch(
        corrected, ["tests/test_config.py"], repo_path=str(tmp_path)
    ) == (True, None)


def test_reject_oversized_diff():
    coder = CoderAgent()
    long_diff = "--- a/src/huge.py\n+++ b/src/huge.py\n" + "\n".join(["+ line"] * 300)
    is_valid, err = coder._validate_patch(long_diff, ["src/huge.py"])
    assert is_valid is False
    assert "safety cap" in err


def test_reject_path_traversal():
    coder = CoderAgent()
    diff = "--- a/../../outside.py\n+++ b/../../outside.py\n@@ -1 +1 @@\n-old\n+new\n"
    valid, error = coder._validate_patch(diff, ["../../outside.py"])
    assert valid is False
    assert "unsafe" in error


@pytest.mark.parametrize("added, expected", [
    ("+    return eval(expression)", "dynamic code execution"),
    ("+api_key = 'this-is-a-hardcoded-secret'", "hardcoded credential")
])
def test_reject_unsafe_added_code(added, expected):
    coder = CoderAgent()
    diff = f"--- a/src/module.py\n+++ b/src/module.py\n@@ -1 +1 @@\n-old\n{added}\n"
    valid, error = coder._validate_patch(diff, ["src/module.py"])
    assert valid is False
    assert expected in error
