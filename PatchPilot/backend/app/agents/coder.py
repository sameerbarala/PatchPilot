"""Coder Agent: Minimal patch generation with mechanical validation."""
import json
import time
import re
import posixpath
import os
import subprocess
import tempfile
import difflib
import ast
import builtins
import symtable
from pathlib import Path
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, ValidationError
from app.integrations.llm import LLMClient
from app.agents.prompts import CODER_SYSTEM_PROMPT, CODER_JSON_SCHEMA


class CoderOutput(BaseModel):
    diff: str
    modified_files: List[str]
    explanation: str
    expected_behavior: str
    no_change_path: str = ""
    no_change_excerpt: str = ""
    blocked_reason: str = ""
    no_change: bool = False
    is_valid: bool = True
    validation_error: Optional[str] = None
    execution_time_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    usage_available: bool = False
    llm_calls: int = 0
    model: str = ""


class CoderAgent:
    """Agent responsible for writing minimal code patches."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    async def run(
        self,
        plan_summary: str,
        relevant_code_snippets: Dict[str, str],
        attempt_number: int = 1,
        feedback: Optional[str] = None,
        previous_diff: Optional[str] = None,
        repo_path: Optional[str] = None,
        reproduction_test_code: Optional[str] = None,
    ) -> CoderOutput:
        start_time = time.time()

        user_prompt = f"PLANNER'S ANALYSIS & FIX PLAN:\n{plan_summary}\n\n"
        user_prompt += "RELEVANT CODE SNIPPETS:\n"
        for fpath, code in relevant_code_snippets.items():
            user_prompt += f"--- {fpath} ---\n{code}\n\n"
            if os.path.basename(fpath).lower() == "readme.md":
                user_prompt += (
                    "README EDIT: This is the complete README file. Add documentation only after its actual final line. "
                    "Do not invent headings or context that are absent from this file.\n\n"
                )

        if attempt_number > 1:
            user_prompt += f"ATTEMPT #{attempt_number} FEEDBACK:\n"
            if feedback:
                user_prompt += f"Failure Diagnostics / Reviewer Comments:\n{feedback}\n\n"
            if previous_diff:
                user_prompt += f"Previous Candidate Diff:\n{previous_diff}\n\n"
            if reproduction_test_code:
                user_prompt += (
                    "REPRODUCTION TEST CONTRACT (match its imports, function names, argument names, "
                    "configuration shape, and expected errors):\n"
                    f"{reproduction_test_code[:6000]}\n\n"
                )
            user_prompt += "Address the failure directly and produce a corrected minimal unified diff.\n"
            if self._test_file_rejection(feedback):
                user_prompt += (
                    "The previous patch changed a protected test file. For coverage work, put the new cases "
                    "in a separate pytest module and leave existing files unchanged. If the exact existing path "
                    "is mandatory, explain the restriction in blocked_reason. Do not claim the tests already exist.\n"
                )
            if feedback and "Generated diff does not apply" in feedback:
                user_prompt += (
                    "PATCH APPLICATION RECOVERY: Treat the current repository snippets and the actual source context "
                    "attached to the patch error as authoritative. The previous hunk context was rejected; do not "
                    "reuse its line numbers or surrounding lines. Rebuild the failed file hunk from exact source lines, "
                    "keep unrelated files and documentation out of this repair, and preserve only changes required "
                    "by the issue. If exact context is insufficient, return a narrowly scoped diff rather than "
                    "inventing source lines.\n"
                )

        response = await self.llm.generate(
            system_prompt=CODER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            json_schema=CODER_JSON_SCHEMA
        )

        duration = int((time.time() - start_time) * 1000)
        if response.parsed_json is None:
            raise ValueError("Coder returned no structured JSON output.")
        try:
            data = CoderOutput.model_validate(response.parsed_json).model_dump()
        except ValidationError as exc:
            raise ValueError(f"Coder output failed schema validation: {exc.errors(include_url=False)}") from None

        diff = data.get("diff", "")
        diff = self._normalize_file_headers(diff)
        if repo_path:
            diff = self._append_readme_additions(diff, repo_path)
            diff = self._reanchor_hunks(diff, repo_path)
        diff = self._correct_hunk_counts(diff)
        # The unified diff is the authoritative description of what will be
        # applied. LLM-produced metadata can omit a path or include prefixes
        # such as "./"; persisting it verbatim causes valid patches to fail.
        modified_files = self._paths_from_diff(diff)
        explanation = data.get("explanation", "")
        expected = data.get("expected_behavior", "")

        # Mechanical validation of the patch
        is_valid, val_err = self._validate_patch(diff, modified_files, repo_path=repo_path)
        if repo_path and self._test_file_rejection(val_err):
            relocated = self._relocate_new_tests(diff, repo_path)
            if relocated:
                paths = self._paths_from_diff(relocated)
                valid, _ = self._validate_patch(relocated, paths, repo_path=repo_path)
                if valid:
                    diff, modified_files, is_valid, val_err = relocated, paths, True, None
                    explanation = f"Added coverage in {paths[0]} while preserving the existing test module."
        evidence_path = data["no_change_path"]
        evidence = data["no_change_excerpt"].strip("\n")
        snippet = relevant_code_snippets.get(evidence_path, "")
        no_change = bool(
            not data["diff"].strip() and not data["modified_files"]
            and explanation.strip() and evidence.strip()
            and f"\n{evidence}\n" in f"\n{snippet}\n"
            and not data["blocked_reason"].strip()
            and not self._test_file_rejection(feedback)
        )
        if not data["diff"].strip() and not no_change:
            if self._test_file_rejection(feedback):
                val_err = feedback
            elif data["blocked_reason"].strip():
                val_err = f"Coder reported a blocker: {data['blocked_reason'].strip()[:500]}"

        return CoderOutput(
            diff=diff,
            modified_files=modified_files,
            explanation=explanation,
            expected_behavior=expected,
            no_change_path=evidence_path if no_change else "",
            no_change_excerpt=evidence if no_change else "",
            no_change=no_change,
            is_valid=is_valid,
            validation_error=None if no_change else val_err,
            execution_time_ms=duration,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            total_tokens=response.total_tokens,
            usage_available=response.usage_available,
            llm_calls=response.llm_calls,
            model=response.model
        )

    @staticmethod
    def _test_file_rejection(feedback: Optional[str]) -> bool:
        return bool(feedback and feedback.startswith("Constraint violation:")
                    and "Existing tests are strictly protected." in feedback)

    def _relocate_new_tests(self, diff: str, repo_path: str) -> Optional[str]:
        """Move standalone test functions from an additions-only patch into a new module."""
        lines = diff.splitlines()
        segments = self._file_segments(diff)
        if len(lines) > 250 or len(segments) != 1 or self._validate_hunk_counts(diff):
            return None
        start, end, old_path, new_path = segments[0]
        path = new_path[2:]
        if start != 0 or old_path != f"a/{path}" or not re.fullmatch(
            r"(?:[\w.-]+/)*(?:test_[\w]+|[\w]+_test)\.py", path
        ):
            return None
        if any(part in {".", "..", ".git"} for part in path.split("/")):
            return None
        root = Path(repo_path).resolve()
        original = root / path
        target = original.with_name(f"test_patchpilot_{original.stem}.py")
        if original.resolve() != original or os.path.lexists(target) or not original.is_file():
            return None
        body = lines[start + 2:end]
        if any(not line.startswith(("@@ ", " ", "+")) for line in body):
            return None
        if self._check_patch_applies(diff, repo_path):
            return None
        additions = "\n".join(line[1:] for line in body if line.startswith("+")).strip("\n")
        try:
            with original.open(encoding="utf-8") as file:
                source = file.read(128_001)
            if len(source) > 128_000:
                return None
            tests = ast.parse(additions).body
            imports = ast.parse(source).body
            if not tests or any(
                not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_")
                or node.decorator_list or node.args.posonlyargs or node.args.args
                or node.args.kwonlyargs or node.args.vararg or node.args.kwarg or node.returns
                for node in tests
            ):
                return None
            symbols = symtable.symtable(additions, path, "exec")
        except (OSError, SyntaxError, ValueError, RecursionError):
            return None

        needed = set()
        pending = list(symbols.get_children())
        while pending:
            table = pending.pop()
            needed.update(s.get_name() for s in table.get_symbols() if s.is_global() and s.is_referenced())
            pending.extend(table.get_children())
        selected = []
        available = set()
        for node in imports:
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            names = {alias.asname or alias.name.split(".")[0] for alias in node.names}
            if names & needed:
                selected.append(ast.get_source_segment(source, node))
                available.update(names)
        if needed - available - set(vars(builtins)):
            return None
        content = "\n\n".join([*(item for item in selected if item), additions]) + "\n"
        return "".join(difflib.unified_diff(
            [], content.splitlines(keepends=True),
            fromfile="/dev/null", tofile=f"b/{target.relative_to(root).as_posix()}",
        ))

    def _validate_patch(
        self,
        diff: str,
        modified_files: List[str],
        repo_path: Optional[str] = None,
    ) -> (bool, Optional[str]):
        """Mechanically validate diff format and forbid modification of test files."""
        if not diff.strip():
            return False, "Generated diff is empty."

        # Rule 1: Must look like a unified diff
        if not ("--- " in diff and "+++ " in diff):
            return False, "Diff does not follow unified diff format (missing '--- ' or '+++ ' headers)."

        # Derive paths from the actual patch, not the model's descriptive
        # modified_files field. This also prevents a mismatched field from
        # bypassing path and test-file protections.
        header_paths = self._paths_from_diff(diff)
        if not header_paths:
            return False, "Diff does not contain a valid '+++ b/<path>' file header."

        # Rule 2: Protect existing tests while allowing genuinely new tests.
        forbidden_patterns = [r"test_.*\.py", r".*_test\.py", r"tests/"]
        for f in header_paths:
            if not isinstance(f, str) or f.startswith("/") or "\\" in f or posixpath.normpath(f).startswith("../") or posixpath.normpath(f) == "..":
                return False, f"Constraint violation: unsafe or non-relative file path '{f}'."
            is_test_path = any(re.search(pat, f) for pat in forbidden_patterns)
            test_exists = not repo_path or os.path.lexists(os.path.join(repo_path, f))
            if is_test_path and test_exists:
                return False, f"Constraint violation: Coder attempted to modify existing test file '{f}'. Existing tests are strictly protected."

        # Also inspect diff headers directly
        for line in diff.split("\n"):
            if line.startswith("+++ b/"):
                path = line[6:].split("\t", 1)[0]
                is_test_path = any(re.search(pat, path) for pat in forbidden_patterns)
                test_exists = not repo_path or os.path.lexists(os.path.join(repo_path, path))
                if is_test_path and test_exists:
                    return False, f"Constraint violation: Diff header touches existing test file '{path}'. Existing tests are strictly protected."

        # Rule 3: Cap patch size (token-efficient requirement: max 200 lines modified)
        if len(diff.split("\n")) > 250:
            return False, "Patch size exceeds safety cap (> 250 diff lines). Please provide a minimal fix."

        hunk_error = self._validate_hunk_counts(diff)
        if hunk_error:
            return False, hunk_error
        added_lines = "\n".join(
            line[1:] for line in diff.splitlines()
            if line.startswith("+") and not line.startswith("+++")
        )
        if re.search(r"\b(?:eval|exec)\s*\(", added_lines):
            return False, "Constraint violation: dynamic code execution is not allowed in generated patches."
        if re.search(r"(?i)(?:api[_-]?key|access[_-]?token|password|secret)\s*=\s*['\"][^'\"]{8,}['\"]", added_lines):
            return False, "Constraint violation: a possible hardcoded credential was detected."
        if "-----BEGIN PRIVATE KEY-----" in added_lines:
            return False, "Constraint violation: private key material is not allowed in a patch."
        if repo_path:
            patch_error = self._check_patch_applies(diff, repo_path)
            if patch_error:
                return False, patch_error
        return True, None

    @staticmethod
    def _paths_from_diff(diff: str) -> List[str]:
        """Return unique destination paths from unified diff file headers."""
        paths = []
        for line in diff.splitlines():
            if line.startswith("+++ b/"):
                path = line[6:].split("\t", 1)[0]
                if path not in paths:
                    paths.append(path)
        return paths

    @staticmethod
    def _normalize_file_headers(diff: str) -> str:
        """Normalize common bare unified-diff paths to git's a/ and b/ form."""
        lines = diff.splitlines()
        normalized = []
        index = 0
        while index < len(lines):
            if (lines[index].startswith("--- ") and index + 1 < len(lines)
                    and lines[index + 1].startswith("+++ ")):
                old_header, new_header = lines[index], lines[index + 1]
                old_path = old_header[4:].split("\t", 1)[0]
                new_path = new_header[4:].split("\t", 1)[0]
                if old_path == "/dev/null":
                    if new_path and not new_path.startswith(("/", "../")) and "\\" not in new_path and not new_path.startswith("b/"):
                        new_header = "+++ b/" + new_header[4:]
                elif old_path and new_path and not old_path.startswith(("/", "../", "a/")) and not new_path.startswith(("/", "../", "b/")) and "\\" not in old_path + new_path and old_path == new_path:
                    old_header = "--- a/" + old_header[4:]
                    new_header = "+++ b/" + new_header[4:]
                elif old_path.startswith("a/") and new_path == old_path[2:]:
                    new_header = "+++ b/" + new_header[4:]
                elif new_path.startswith("b/") and old_path == new_path[2:]:
                    old_header = "--- a/" + old_header[4:]
                normalized.extend((old_header, new_header))
                index += 2
                continue
            normalized.append(lines[index])
            index += 1
        return "\n".join(normalized) + ("\n" if diff.endswith(("\n", "\r")) else "")

    @staticmethod
    def _file_segments(diff: str) -> List[tuple[int, int, str, str]]:
        """Find file-diff ranges and their old/new paths."""
        lines = diff.splitlines()
        starts = [
            i for i in range(len(lines) - 1)
            if lines[i].startswith("--- ") and lines[i + 1].startswith("+++ ")
        ]
        segments = []
        for index, start in enumerate(starts):
            end = starts[index + 1] if index + 1 < len(starts) else len(lines)
            old_path = lines[start][4:].split("\t", 1)[0]
            new_path = lines[start + 1][4:].split("\t", 1)[0]
            segments.append((start, end, old_path, new_path))
        return segments

    @staticmethod
    def _append_readme_additions(diff: str, repo_path: str) -> str:
        """Rebuild additions-only README edits as an exact append to the current file."""
        lines = diff.splitlines()
        segments = CoderAgent._file_segments(diff)
        replacements = []
        for start, end, _, new_path in segments:
            if new_path != "b/README.md":
                continue
            segment = lines[start:end]
            additions = [
                line[1:] for line in segment
                if line.startswith("+") and not line.startswith("+++")
            ]
            has_deletions = any(
                line.startswith("-") and not line.startswith("---")
                for line in segment
            )
            if not additions or has_deletions:
                continue
            readme_path = os.path.realpath(os.path.join(repo_path, "README.md"))
            root = os.path.realpath(repo_path)
            if not readme_path.startswith(root + os.sep) or not os.path.isfile(readme_path):
                continue
            try:
                original = open(readme_path, "r", encoding="utf-8").read()
            except (OSError, UnicodeDecodeError):
                continue
            addition = "\n".join(additions) + "\n"
            if addition.strip() in original:
                replacements.append((start, end, []))
                continue
            updated = original
            if updated and not updated.endswith("\n"):
                updated += "\n"
            updated += addition
            generated = CoderAgent._unified_file_diff(original, updated, "README.md")
            replacements.append((start, end, generated.splitlines()))

        for start, end, replacement in reversed(replacements):
            lines[start:end] = replacement
        return "\n".join(lines) + ("\n" if diff.endswith(("\n", "\r")) else "")

    @staticmethod
    def _reanchor_hunks(diff: str, repo_path: str) -> str:
        """Rebuild hunks against repository text, repairing stale line numbers/context."""
        lines = diff.splitlines()
        rebuilt_segments = []
        root = os.path.realpath(repo_path)
        for start, end, old_path, new_path in CoderAgent._file_segments(diff):
            if not new_path.startswith("b/"):
                return diff
            relative_path = new_path[2:]
            target_path = os.path.realpath(os.path.join(root, relative_path))
            if not target_path.startswith(root + os.sep):
                return diff

            if old_path == "/dev/null":
                body = lines[start + 2:end]
                if os.path.lexists(os.path.join(root, relative_path)):
                    return diff
                if relative_path.endswith(".py"):
                    body = CoderAgent._repair_new_python_hunk(body)
                new_lines = []
                for line in body:
                    if line.startswith("@@ "):
                        continue
                    if line.startswith("+") and not line.startswith("+++"):
                        new_lines.append(line[1:])
                    elif line.startswith("\\"):
                        continue
                    else:
                        return diff
                new_text = "\n".join(new_lines) + "\n"
                rebuilt_segments.extend(difflib.unified_diff(
                    [], new_text.splitlines(keepends=True),
                    fromfile="/dev/null", tofile=f"b/{relative_path}", n=3,
                ))
                continue

            if not os.path.isfile(target_path):
                return diff
            try:
                with open(target_path, "r", encoding="utf-8") as source:
                    old_text = source.read()
            except (OSError, UnicodeDecodeError):
                return diff
            original_lines = old_text.splitlines()
            updated_lines = list(original_lines)

            cursor = start + 2
            while cursor < end:
                if not lines[cursor].startswith("@@ "):
                    cursor += 1
                    continue
                hunk_end = cursor + 1
                while hunk_end < end and not lines[hunk_end].startswith(("@@ ", "diff --git ")):
                    if (lines[hunk_end].startswith("--- ") and hunk_end + 1 < end
                            and lines[hunk_end + 1].startswith("+++ ")):
                        break
                    hunk_end += 1
                old_side, new_side = [], []
                context_positions = []
                for line in lines[cursor + 1:hunk_end]:
                    if line.startswith(" "):
                        context_positions.append((len(old_side), len(new_side)))
                        old_side.append(line[1:])
                        new_side.append(line[1:])
                    elif line.startswith("-"):
                        old_side.append(line[1:])
                    elif line.startswith("+"):
                        new_side.append(line[1:])
                    elif line.startswith("\\"):
                        continue
                    elif line == "":
                        # Models sometimes omit the required unified-diff
                        # context prefix on empty lines; treat these as blank
                        # context and regenerate a canonical patch below.
                        old_side.append("")
                        new_side.append("")
                    else:
                        return diff

                if context_positions:
                    repaired = CoderAgent._repair_single_character_context(
                        old_side, new_side, context_positions, original_lines
                    )
                    if not repaired:
                        return diff

                # Prefer replacing the complete, exact hunk when its source
                # context occurs once. Resolving individual insertions can be
                # ambiguous when a file repeats common lines such as
                # ``parser.add_argument(``, even though the surrounding hunk
                # identifies one precise location. A unique whole-hunk match is
                # stronger evidence and lets us regenerate canonical line
                # numbers and blank-line context from the checked-out source.
                exact_positions = CoderAgent._find_subsequence(updated_lines, old_side)
                if old_side and len(exact_positions) == 1:
                    position = exact_positions[0]
                    updated_lines[position:position + len(old_side)] = new_side
                    cursor = hunk_end
                    continue

                matcher = difflib.SequenceMatcher(a=old_side, b=new_side, autojunk=False)
                edits = [op for op in matcher.get_opcodes() if op[0] != "equal"]
                # The fallback tolerates blank-line drift only. A unique
                # removed line alone might belong to an unrelated function.
                nonblank_context = [line for line in old_side if line.strip()]
                indexed_lines = [(i, line) for i, line in enumerate(updated_lines) if line.strip()]
                anchors = CoderAgent._find_subsequence(
                    [line for _, line in indexed_lines], nonblank_context
                )
                if len(anchors) != 1:
                    return diff
                first = indexed_lines[anchors[0]][0]
                last = indexed_lines[anchors[0] + len(nonblank_context) - 1][0]
                for _, i1, i2, j1, j2 in reversed(edits):
                    old_block = old_side[i1:i2]
                    new_block = new_side[j1:j2]
                    if old_block:
                        positions = CoderAgent._find_subsequence(updated_lines, old_block)
                        if len(positions) != 1 or not (first <= positions[0] and positions[0] + len(old_block) - 1 <= last):
                            return diff
                        position = positions[0]
                    else:
                        position = CoderAgent._find_insertion_point(
                            updated_lines, old_side, i1
                        )
                        if position is None or not first <= position <= last + 1:
                            return diff
                    updated_lines[position:position + len(old_block)] = new_block
                cursor = hunk_end

            if updated_lines == original_lines:
                continue
            new_text = "\n".join(updated_lines)
            if old_text.endswith("\n"):
                new_text += "\n"
            rebuilt_segments.append(
                CoderAgent._unified_file_diff(old_text, new_text, relative_path)
            )
        return "".join(rebuilt_segments)

    @staticmethod
    def _repair_new_python_hunk(body: List[str]) -> List[str]:
        """A single new-file hunk can contain only additions."""
        if not body or not re.fullmatch(r"@@ -0(?:,0)? \+1(?:,\d+)? @@.*", body[0]):
            return body
        content = body[1:]
        if not content or any(line.startswith(("-", "\\", "@@", "diff --git ", "+++ ")) for line in content):
            return body
        if all(line.startswith("+") for line in content):
            return body
        source_lines = [line[1:] if line.startswith("+") else line for line in content]
        try:
            ast.parse("\n".join(source_lines) + "\n")
        except (SyntaxError, ValueError, RecursionError):
            return body
        return [body[0], *("+" + line for line in source_lines)]

    @staticmethod
    def _repair_single_character_context(
        old_side: List[str],
        new_side: List[str],
        context_positions: List[tuple[int, int]],
        source_lines: List[str],
    ) -> bool:
        """Repair only uniquely anchored one-character mistakes in context lines.

        LLM diffs occasionally corrupt a quote or punctuation character in an
        otherwise exact context line. A repair is safe only when unique exact
        context anchors bound exactly one source line and that line differs by
        one character. All other malformed context is left for normal rejection.
        """
        def one_character_apart(left: str, right: str) -> bool:
            if abs(len(left) - len(right)) > 1:
                return False
            if len(left) == len(right):
                return sum(a != b for a, b in zip(left, right)) == 1
            shorter, longer = sorted((left, right), key=len)
            i = j = edits = 0
            while i < len(shorter) and j < len(longer):
                if shorter[i] == longer[j]:
                    i += 1
                    j += 1
                else:
                    edits += 1
                    j += 1
                    if edits > 1:
                        return False
            return True

        occurrences: Dict[str, List[int]] = {}
        for line in set(old_side):
            positions = [index for index, source_line in enumerate(source_lines) if source_line == line]
            if len(positions) == 1:
                occurrences[line] = positions

        for old_index, new_index in context_positions:
            context_line = old_side[old_index]
            if context_line in source_lines:
                continue

            previous = [
                (index, occurrences[old_side[index]][0])
                for index, _ in context_positions
                if index < old_index and old_side[index] in occurrences
            ]
            following = [
                (index, occurrences[old_side[index]][0])
                for index, _ in context_positions
                if index > old_index and old_side[index] in occurrences
            ]
            if not previous or not following:
                return False
            _, before_pos = max(previous, key=lambda item: item[0])
            _, after_pos = min(following, key=lambda item: item[0])
            if after_pos <= before_pos:
                return False

            candidates = [
                source_lines[position]
                for position in range(before_pos + 1, after_pos)
                if one_character_apart(context_line, source_lines[position])
            ]
            if len(candidates) != 1:
                return False
            old_side[old_index] = candidates[0]
            new_side[new_index] = candidates[0]

        return True

    @staticmethod
    def _unified_file_diff(old_text: str, new_text: str, relative_path: str) -> str:
        """Create a Git-applicable diff, including the no-final-newline marker when needed."""
        old_has_newline = old_text.endswith("\n")
        new_has_newline = new_text.endswith("\n")
        old_for_diff = old_text if old_has_newline else old_text + "\n"
        new_for_diff = new_text if new_has_newline else new_text + "\n"
        output = list(difflib.unified_diff(
            old_for_diff.splitlines(keepends=True),
            new_for_diff.splitlines(keepends=True),
            fromfile=f"a/{relative_path}", tofile=f"b/{relative_path}", n=3,
        ))
        if not old_has_newline and old_text:
            old_final_line = old_text.splitlines()[-1]
            marker_line = f" {old_final_line}\n"
            positions = [i for i, line in enumerate(output) if line == marker_line]
            if positions:
                output.insert(positions[-1] + 1, "\\ No newline at end of file\n")
        return "".join(output)

    @staticmethod
    def _find_subsequence(source: List[str], target: List[str]) -> List[int]:
        if not target:
            return []
        return [
            index for index in range(len(source) - len(target) + 1)
            if source[index:index + len(target)] == target
        ]

    @staticmethod
    def _find_insertion_point(source: List[str], old_side: List[str], offset: int) -> Optional[int]:
        """Find a unique insertion point from up to three lines of neighboring context."""
        for width in range(min(3, len(old_side)), 0, -1):
            before = old_side[max(0, offset - width):offset]
            after = old_side[offset:offset + width]
            candidates = []
            for position in range(len(source) + 1):
                if before and source[max(0, position - len(before)):position] != before:
                    continue
                if after and source[position:position + len(after)] != after:
                    continue
                if (before or after) and (not before or position >= len(before)):
                    candidates.append(position)
            if len(candidates) == 1:
                return candidates[0]
        return None

    @staticmethod
    def _check_patch_applies(diff: str, repo_path: str) -> Optional[str]:
        """Check patch context with Git before a candidate reaches the Tester."""
        patch_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".patch", prefix="patchpilot-check-", delete=False
            ) as patch_file:
                patch_file.write(diff)
                patch_path = patch_file.name
            result = subprocess.run(
                ["git", "apply", "--check", "--unidiff-zero", patch_path],
                cwd=repo_path,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if result.returncode:
                detail = (result.stderr or result.stdout).strip()
                context = CoderAgent._failure_source_context(detail, repo_path, diff)
                return (
                    "Generated diff does not apply to the repository. Regenerate it with exact source context shown below; "
                    "do not invent surrounding context. "
                    f"{detail[:1000]}{context}"
                )
            return None
        except (OSError, subprocess.SubprocessError) as exc:
            return f"Could not validate the diff against the repository: {exc}"
        finally:
            if patch_path:
                try:
                    os.unlink(patch_path)
                except OSError:
                    pass

    @staticmethod
    def _failure_source_context(error: str, repo_path: str, diff: str = "") -> str:
        """Attach current source lines aligned to a failed hunk, not its stale offset."""
        match = re.search(r"patch failed: ([^:\\s]+):(\d+)", error)
        if not match:
            return ""
        relative_path, line_text = match.groups()
        root = os.path.realpath(repo_path)
        source_path = os.path.realpath(os.path.join(root, relative_path))
        if not source_path.startswith(root + os.sep) or not os.path.isfile(source_path):
            return ""
        try:
            with open(source_path, "r", encoding="utf-8") as source:
                lines = source.readlines()
            line_number = int(line_text)
            source_lines = [line.rstrip("\n") for line in lines]
            patch_lines = diff.splitlines()
            old_context: List[str] = []
            for seg_start, seg_end, old_header, new_header in CoderAgent._file_segments(diff):
                if new_header != f"b/{relative_path}" and old_header != f"a/{relative_path}":
                    continue
                segment = patch_lines[seg_start:seg_end]
                headers = [i for i, item in enumerate(segment) if item.startswith("@@ ")]
                if headers:
                    def declared_line(index: int) -> int:
                        header_match = re.match(r"^@@ -(\d+)", segment[index])
                        return int(header_match.group(1)) if header_match else line_number

                    hunk_index = min(headers, key=lambda i: abs(declared_line(i) - line_number))
                    for item in segment[hunk_index + 1:]:
                        if item.startswith("@@ "):
                            break
                        if item.startswith((" ", "-")):
                            old_context.append(item[1:])
                break

            best_block = None
            if old_context:
                best_block = max(
                    difflib.SequenceMatcher(
                        a=source_lines, b=old_context, autojunk=False
                    ).get_matching_blocks(),
                    key=lambda block: block.size,
                    default=None,
                )
            if best_block and best_block.size:
                start = max(1, best_block.a + 1 - 4)
                end = min(len(lines), best_block.a + best_block.size + 4)
            else:
                start = max(1, line_number - 4)
                end = min(len(lines), line_number + 4)
            excerpt = "".join(
                f"{number}: {lines[number - 1]}"
                for number in range(start, end + 1)
            )
            return f"\nActual repository context from {relative_path}, lines {start}-{end} (aligned to the failed hunk):\n{excerpt}"
        except (OSError, UnicodeDecodeError):
            return ""

    @staticmethod
    def _validate_hunk_counts(diff: str) -> Optional[str]:
        """Reject malformed unified-diff hunks before sending them to the Tester."""
        lines = diff.splitlines()
        hunk_header = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
        found_hunk = False
        index = 0
        while index < len(lines):
            match = hunk_header.match(lines[index])
            if not match:
                index += 1
                continue

            found_hunk = True
            expected_old = int(match.group(2) or 1)
            expected_new = int(match.group(4) or 1)
            actual_old = 0
            actual_new = 0
            index += 1
            while index < len(lines) and not lines[index].startswith(("@@ ", "diff --git ")):
                line = lines[index]
                next_is_file_header = (
                    line.startswith(("--- a/", "--- /dev/null"))
                    and index + 1 < len(lines)
                    and lines[index + 1].startswith("+++ b/")
                )
                if next_is_file_header and actual_old == expected_old and actual_new == expected_new:
                    break
                if line.startswith(" "):
                    actual_old += 1
                    actual_new += 1
                elif line.startswith("-"):
                    actual_old += 1
                elif line.startswith("+"):
                    actual_new += 1
                elif not line.startswith("\\"):
                    return f"Malformed unified diff line in hunk: {line[:120]!r}. Return only context, added (+), or removed (-) lines."
                index += 1

            if actual_old != expected_old or actual_new != expected_new:
                return (
                    "Unified diff hunk line counts do not match its body: "
                    f"header expects {expected_old} removed/context and {expected_new} added/context lines, "
                    f"but found {actual_old} and {actual_new}. Correct every @@ hunk count."
                )

        if not found_hunk:
            return "Unified diff contains no @@ hunk. Include a valid hunk header and changed lines."
        return None

    @staticmethod
    def _correct_hunk_counts(diff: str) -> str:
        """Recompute unified-diff hunk lengths from the actual +/-/context body."""
        lines = diff.splitlines()
        header = re.compile(r"^(@@ -\d+)(?:,\d+)?( \+\d+)(?:,\d+)?( @@.*)$")
        normalized: List[str] = []
        index = 0
        while index < len(lines):
            match = header.match(lines[index])
            if not match:
                normalized.append(lines[index])
                index += 1
                continue

            hunk_lines = [lines[index]]
            old_count = 0
            new_count = 0
            index += 1
            while index < len(lines):
                line = lines[index]
                next_is_file_header = (
                    line.startswith(("--- a/", "--- /dev/null"))
                    and index + 1 < len(lines)
                    and lines[index + 1].startswith("+++ b/")
                )
                # A new-file hunk has zero old lines. Still stop at the next
                # file header or those header lines are miscounted as hunk edits.
                if line.startswith(("@@ ", "diff --git ")) or next_is_file_header:
                    break
                if line.startswith(" "):
                    old_count += 1
                    new_count += 1
                elif line.startswith("-"):
                    old_count += 1
                elif line.startswith("+"):
                    new_count += 1
                elif line.startswith("\\"):
                    pass
                else:
                    # Keep invalid lines so the strict validator can reject the patch.
                    hunk_lines.append(line)
                    index += 1
                    continue
                hunk_lines.append(line)
                index += 1

            normalized.append(f"{match.group(1)},{old_count}{match.group(2)},{new_count}{match.group(3)}")
            normalized.extend(hunk_lines[1:])

        # A patch file must end with a newline even if the model omitted one.
        return "\n".join(normalized) + "\n"
