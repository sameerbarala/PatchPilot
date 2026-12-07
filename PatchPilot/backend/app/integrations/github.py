"""GitHub REST API and Git repository integration."""
import os
import re
import ast
import shutil
import time
from itertools import islice
from urllib.parse import urlparse, quote
from typing import Dict, List, Optional, Any, Tuple
from app.core.config import settings


class GitHubClient:
    """Client for interacting with GitHub REST API and local Git clones."""

    def __init__(self, token: Optional[str] = None):
        self.token = settings.GITHUB_TOKEN if token is None else token
        self._gh = None
        self._init_github()

    def _init_github(self):
        if self.token:
            try:
                from github import Github, Auth
                auth = Auth.Token(self.token)
                self._gh = Github(auth=auth, timeout=15)
            except Exception as e:
                print(f"[GitHubClient] GitHub client initialization failed ({type(e).__name__}).")
                self._gh = None

    def is_configured(self) -> bool:
        return bool(self.token and self._gh)

    def get_user_status(self) -> Dict[str, Any]:
        """Check authenticated user and accessible repo count."""
        if not self.is_configured():
            return {
                "connected": False,
                "token_configured": bool(self.token),
                "username": None,
                "accessible_repos_count": 0,
                "error": "GITHUB_TOKEN not provided or invalid"
            }
        try:
            user = self._gh.get_user()
            repos = list(islice(user.get_repos(), 10))
            return {
                "connected": True,
                "token_configured": True,
                "username": user.login,
                "accessible_repos_count": len(repos),
                "error": None
            }
        except Exception as e:
            return {
                "connected": False,
                "token_configured": True,
                "username": None,
                "accessible_repos_count": 0,
                "error": str(e)
            }

    def list_repositories(self) -> List[Dict[str, Any]]:
        """List repositories accessible to the user."""
        if not self.is_configured():
            return []

        try:
            repos = []
            for r in islice(self._gh.get_user().get_repos(sort="updated"), 25):
                repos.append({
                    "id": str(r.id),
                    "github_url": r.html_url,
                    "full_name": r.full_name,
                    "name": r.name,
                    "description": r.description or "",
                    "default_branch": r.default_branch,
                    "language": r.language or "Python",
                    "is_connected": True
                })
            return repos
        except Exception as e:
            print(f"[GitHubClient] Repository listing failed ({type(e).__name__}).")
            return []

    def parse_issue_url(self, url: str) -> Tuple[Optional[str], Optional[int]]:
        """Extract repo full name and issue number from a GitHub URL."""
        # e.g. https://github.com/owner/repo/issues/42
        parsed = urlparse(url)
        match = re.fullmatch(r"/([^/]+)/([^/]+)/issues/(\d+)/?", parsed.path)
        if parsed.scheme == "https" and parsed.netloc.lower() == "github.com" and match:
            return f"{match.group(1)}/{match.group(2)}", int(match.group(3))
        return None, None

    def parse_repository_url(self, url: str) -> Optional[str]:
        """Accept only a canonical GitHub repository URL, with an optional .git suffix."""
        parsed = urlparse(url)
        match = re.fullmatch(r"/([^/]+)/([^/]+)/?", parsed.path)
        if parsed.scheme != "https" or parsed.netloc.lower() != "github.com" or not match:
            return None
        owner, repo = match.groups()
        repo = repo.removesuffix(".git")
        if repo in {".", ".."}:
            return None
        return f"{owner}/{repo}"

    def list_open_issues(self, repo_full_name: str) -> List[Dict[str, Any]]:
        """Return open issues for a repository, excluding pull requests."""
        if not self.is_configured():
            raise RuntimeError("GitHub is not configured. Set GITHUB_TOKEN to list repository issues.")
        try:
            repo = self._gh.get_repo(repo_full_name)
            issues = []
            for issue in islice(repo.get_issues(state="open"), 100):
                if getattr(issue, "pull_request", None):
                    continue
                issues.append({
                    "issue_number": issue.number,
                    "title": issue.title,
                    "body": issue.body or "",
                    "url": issue.html_url,
                    "repo_full_name": repo.full_name,
                })
            return issues
        except Exception as exc:
            raise RuntimeError(f"Failed to list issues from {repo_full_name}: {exc}") from exc

    def get_issue_details(self, repo_full_name: str, issue_number: int) -> Dict[str, Any]:
        """Fetch title, body, and comments of an issue."""
        if not self.is_configured():
            raise RuntimeError("GitHub is not configured. Set GITHUB_TOKEN to validate issues.")

        try:
            repo = self._gh.get_repo(repo_full_name)
            issue = repo.get_issue(issue_number)
            if getattr(issue, "pull_request", None):
                raise ValueError("The supplied URL points to a pull request, not an issue.")
            comments = [comment.body for comment in islice(issue.get_comments(), 5)]
            return {
                "title": issue.title,
                "body": issue.body or "",
                "comments": comments
            }
        except Exception as e:
            raise RuntimeError(f"Failed to fetch issue from GitHub: {e}")

    def clone_repository(self, repo_full_name: str, target_dir: str) -> str:
        """Clone the requested repository; never substitute fabricated source code."""
        if not self.is_configured():
            raise RuntimeError("GitHub is not configured. Set GITHUB_TOKEN before cloning repositories.")
        os.makedirs(target_dir, exist_ok=True)
        import git
        clone_url = f"https://x-access-token:{self.token}@github.com/{repo_full_name}.git"
        try:
            repository = git.Repo.clone_from(clone_url, target_dir, depth=1)
            repository.remotes.origin.set_url(f"https://github.com/{repo_full_name}.git")
        except Exception as exc:
            shutil.rmtree(target_dir, ignore_errors=True)
            safe_error = str(exc).replace(self.token, "[redacted]") if self.token else str(exc)
            raise RuntimeError(f"Failed to clone {repo_full_name}: {safe_error}") from exc
        return target_dir

    def extract_file_tree(self, repo_path: str, max_depth: int = 3) -> str:
        """Extract a token-compact repository directory tree."""
        lines = []
        base_depth = repo_path.rstrip(os.sep).count(os.sep)

        for root, dirs, files in os.walk(repo_path):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("venv", "__pycache__", "node_modules")]
            current_depth = root.count(os.sep) - base_depth
            if current_depth > max_depth:
                continue

            rel_path = os.path.relpath(root, repo_path)
            indent = "  " * current_depth
            if rel_path != ".":
                lines.append(f"{indent}{os.path.basename(root)}/")

            file_indent = "  " * (current_depth + 1)
            for f in files:
                if f.endswith((".py", ".md", ".txt", ".toml", ".cfg", ".json")):
                    lines.append(f"{file_indent}{f}")

        return "\n".join(lines)

    def extract_python_summaries(self, repo_path: str) -> Dict[str, List[str]]:
        """Token-efficient extraction of classes, functions, and docstrings using AST."""
        summaries = {}
        for root, _, files in os.walk(repo_path):
            for file in files:
                if file.endswith(".py") and not file.startswith("test_") and "test" not in root:
                    full_path = os.path.join(root, file)
                    rel_path = os.path.relpath(full_path, repo_path)
                    try:
                        with open(full_path, "r", encoding="utf-8") as f:
                            tree = ast.parse(f.read(), filename=rel_path)

                        funcs = []
                        for node in ast.walk(tree):
                            if isinstance(node, ast.FunctionDef):
                                args = [a.arg for a in node.args.args]
                                funcs.append(f"def {node.name}({', '.join(args)}) [line {node.lineno}]")
                            elif isinstance(node, ast.ClassDef):
                                funcs.append(f"class {node.name} [line {node.lineno}]")

                        if funcs:
                            summaries[rel_path] = funcs
                    except Exception:
                        pass
        return summaries

    def create_branch_and_pr(
        self,
        repo_full_name: str,
        branch_name: str,
        commit_message: str,
        pr_title: str,
        pr_body: str,
        diff_content: str,
        verified_base_sha: Optional[str] = None,
    ) -> Tuple[Optional[str], Optional[int]]:
        """Create a dedicated branch and open a pull request without merging."""
        if not self.is_configured():
            raise RuntimeError("GitHub is not configured; cannot create a pull request.")

        try:
            repo = self._gh.get_repo(repo_full_name)
            import tempfile
            import git
            default_branch = repo.default_branch
            if branch_name == default_branch:
                raise RuntimeError("Publishing requires a dedicated branch distinct from the default branch.")
            permissions = getattr(repo, "permissions", None)
            can_push_upstream = bool(getattr(permissions, "push", False))
            target_repo = repo
            pr_head = branch_name

            if not can_push_upstream:
                account = self._gh.get_user()
                fork_name = f"{account.login}/{repo.name}"
                try:
                    candidate = self._gh.get_repo(fork_name)
                    parent = getattr(candidate, "parent", None)
                    if candidate.fork and parent and parent.full_name.lower() == repo.full_name.lower():
                        target_repo = candidate
                    else:
                        target_repo = None
                except Exception as lookup_error:
                    if getattr(lookup_error, "status", None) != 404:
                        raise
                    target_repo = None

                if target_repo is None:
                    try:
                        target_repo = repo.create_fork()
                        target_repo = self._gh.get_repo(target_repo.full_name)
                    except Exception as fork_error:
                        if getattr(fork_error, "status", None) == 403:
                            raise RuntimeError(
                                f"GitHub refused to create a fork for {repo.full_name}. For this public upstream, "
                                "GitHub documents that fine-grained personal access tokens cannot contribute to public "
                                "repositories where you are not a member. Configure GITHUB_TOKEN with a classic "
                                "personal access token that has the public_repo scope (use repo only when private "
                                "repositories are required), then restart the backend and retry PR creation. "
                                "PatchPilot will write only to your fork and open a pull request; it never pushes to "
                                "the upstream default branch or merges."
                            ) from fork_error
                        raise
                pr_head = f"{target_repo.owner.login}:{branch_name}"

            for existing_pr in repo.get_pulls(state="open", head=pr_head):
                return existing_pr.html_url, existing_pr.number

            with tempfile.TemporaryDirectory(prefix="patchpilot-pr-") as workdir:
                # Build the patch branch from upstream. A fork's default branch can
                # lag behind upstream or contain unrelated edits, causing a verified
                # diff to fail to apply. The branch is still pushed only to the fork.
                source_clone_url = (
                    f"https://x-access-token:{quote(self.token, safe='')}"
                    f"@github.com/{repo.full_name}.git"
                )
                target_clone_url = (
                    f"https://x-access-token:{quote(self.token, safe='')}"
                    f"@github.com/{target_repo.full_name}.git"
                )
                clone_git = git.Git()
                with clone_git.custom_environment(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never"):
                    clone_git.clone(
                        "--depth=1", "--branch", default_branch, "--", source_clone_url, workdir,
                        kill_after_timeout=30,
                    )
                checkout = git.Repo(workdir)
                if verified_base_sha and checkout.head.commit.hexsha != verified_base_sha:
                    raise RuntimeError("The upstream branch changed since testing. Start a fresh analysis on its current commit.")
                # Avoid retaining credentials in the checkout config except while
                # pushing the dedicated branch to the authorized target repository.
                checkout.remotes.origin.set_url(
                    f"https://github.com/{target_repo.full_name}.git"
                )
                checkout.git.checkout("-b", branch_name)
                patch_file = os.path.join(workdir, ".patchpilot.diff")
                with open(patch_file, "w", encoding="utf-8") as patch:
                    patch.write(diff_content)
                if checkout.git.apply("--check", "--unidiff-zero", patch_file, with_exceptions=False):
                    raise RuntimeError("The reviewed diff no longer applies to the repository head.")
                checkout.git.apply("--unidiff-zero", patch_file)
                os.remove(patch_file)
                checkout.git.add(A=True)
                if not checkout.index.diff("HEAD"):
                    raise RuntimeError("The generated patch did not create a commit-worthy change.")
                with checkout.config_writer() as writer:
                    writer.set_value("user", "name", "PatchPilot")
                    writer.set_value("user", "email", "patchpilot[bot]@users.noreply.github.com")
                commit = checkout.index.commit(commit_message)
                ref_name = f"heads/{branch_name}"
                remote_sha = self._ref_sha(target_repo, ref_name)
                if remote_sha:
                    remote_commit = target_repo.get_git_commit(remote_sha)
                    if (
                        remote_commit.tree.sha != commit.tree.hexsha
                        or [parent.sha for parent in remote_commit.parents]
                        != [parent.hexsha for parent in commit.parents]
                    ):
                        raise RuntimeError(f"Remote branch {pr_head} already contains different changes. Start a fresh analysis.")
                else:
                    checkout.remotes.origin.set_url(target_clone_url)
                    try:
                        with checkout.git.custom_environment(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never"):
                            push_result = checkout.remotes.origin.push(
                                refspec=f"HEAD:refs/heads/{branch_name}", kill_after_timeout=30,
                            )
                        rejected = [entry.summary.strip() for entry in push_result if entry.flags & git.PushInfo.ERROR]
                        if rejected:
                            raise RuntimeError(f"Git rejected the push to {target_repo.full_name}: {'; '.join(rejected)}")
                        push_result.raise_if_error()
                    finally:
                        checkout.remotes.origin.set_url(f"https://github.com/{target_repo.full_name}.git")
                    for delay in (0, 0.5, 1, 2):
                        if delay:
                            time.sleep(delay)
                        remote_sha = self._ref_sha(target_repo, ref_name)
                        if remote_sha:
                            break
                    if remote_sha != commit.hexsha:
                        raise RuntimeError(
                            f"GitHub did not confirm the pushed commit on {target_repo.full_name}:{branch_name}. "
                            "Check write access and branch rules, then retry PR creation."
                        )

            pr = repo.create_pull(
                title=pr_title,
                body=pr_body,
                head=pr_head,
                base=default_branch
            )
            return pr.html_url, pr.number
        except Exception as e:
            safe_error = str(e)
            if self.token:
                safe_error = safe_error.replace(quote(self.token, safe=""), "[redacted]")
                safe_error = safe_error.replace(self.token, "[redacted]")
            raise RuntimeError(f"Failed to create GitHub pull request: {safe_error}") from e

    @staticmethod
    def _ref_sha(repo, ref_name: str) -> Optional[str]:
        try:
            return repo.get_git_ref(ref_name).object.sha
        except Exception as exc:
            if getattr(exc, "status", None) == 404:
                return None
            raise

    def close_pr(self, repo_full_name: str, pr_number: int, comment: str) -> bool:
        """Close a PR upon developer rejection (never merges)."""
        if not self.is_configured():
            return False
        try:
            repo = self._gh.get_repo(repo_full_name)
            pr = repo.get_pull(pr_number)
            pr.create_issue_comment(f"PatchPilot: Pull Request rejected by human reviewer.\n\nReason: {comment}")
            pr.edit(state="closed")
            return True
        except Exception as e:
            print(f"[GitHubClient] PR close failed ({type(e).__name__}).")
            return False
