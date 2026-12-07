"""Regression tests for publishing a verified patch from the upstream base."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import git
import pytest
from github import GithubException

from app.integrations.github import GitHubClient


@pytest.mark.parametrize("scenario", ["success", "rejected", "reuse", "base_changed"])
def test_pr_branch_clones_upstream_but_pushes_to_user_fork(monkeypatch, scenario):
    upstream = SimpleNamespace(
        full_name="upstream/project",
        name="project",
        default_branch="main",
        permissions=SimpleNamespace(push=False),
        create_fork=MagicMock(),
    )
    fork = SimpleNamespace(
        full_name="contributor/project",
        name="project",
        owner=SimpleNamespace(login="contributor"),
        fork=True,
        parent=SimpleNamespace(full_name="upstream/project"),
        get_git_ref=MagicMock(),
        get_git_commit=MagicMock(),
    )
    upstream.create_fork.return_value = fork
    upstream.get_pulls = MagicMock(return_value=[])
    upstream.create_pull = MagicMock(
        return_value=SimpleNamespace(
            html_url="https://github.com/upstream/project/pull/7", number=7
        )
    )

    api = MagicMock()
    api.get_repo.side_effect = lambda name: upstream if name == "upstream/project" else fork
    api.get_user.return_value = SimpleNamespace(login="contributor")

    checkout = MagicMock()
    checkout.git.apply.return_value = ""
    checkout.index.diff.return_value = [object()]
    checkout.head.commit.hexsha = "base-sha"
    checkout.index.commit.return_value = SimpleNamespace(
        hexsha="patch-sha", tree=SimpleNamespace(hexsha="tree-sha"),
        parents=[SimpleNamespace(hexsha="base-sha")],
    )
    present = SimpleNamespace(object=SimpleNamespace(sha="patch-sha"))
    missing = GithubException(404, {"message": "Not Found"}, None)
    fork.get_git_ref.side_effect = [present] if scenario == "reuse" else [missing, missing, present]
    fork.get_git_commit.return_value = SimpleNamespace(
        tree=SimpleNamespace(sha="tree-sha"), parents=[SimpleNamespace(sha="base-sha")],
    )
    push = checkout.remotes.origin.push
    if scenario == "rejected":
        push.return_value.raise_if_error.side_effect = RuntimeError("push rejected")
    monkeypatch.setattr("app.integrations.github.time.sleep", lambda _delay: None)
    cloned = {}

    clone_git = MagicMock()
    def clone(*args, **kwargs):
        cloned.update(args=args, kwargs=kwargs)
    clone_git.clone.side_effect = clone
    monkeypatch.setattr(git, "Git", lambda: clone_git)
    monkeypatch.setattr(git, "Repo", lambda path: checkout)
    client = GitHubClient(token="secret-token")
    client._gh = api

    params = dict(
        repo_full_name="upstream/project",
        branch_name="patchpilot/fix-issue-124-test",
        commit_message="fix: issue 124",
        pr_title="Fix issue 124",
        pr_body="Please review",
        diff_content="diff --git a/example.py b/example.py\n",
        verified_base_sha="old-sha" if scenario == "base_changed" else "base-sha",
    )
    if scenario in {"rejected", "base_changed"}:
        expected = "push rejected" if scenario == "rejected" else "branch changed since testing"
        with pytest.raises(RuntimeError, match=expected):
            client.create_branch_and_pr(**params)
        upstream.create_pull.assert_not_called()
        if scenario == "base_changed":
            push.assert_not_called()
        return
    result = client.create_branch_and_pr(**params)

    assert cloned["args"][:-1] == (
        "--depth=1", "--branch", "main", "--",
        "https://x-access-token:secret-token@github.com/upstream/project.git",
    )
    assert cloned["kwargs"] == {"kill_after_timeout": 30}
    assert checkout.remotes.origin.set_url.call_args_list[0].args == (
        "https://github.com/contributor/project.git",
    )
    if scenario == "reuse":
        push.assert_not_called()
    else:
        assert checkout.remotes.origin.set_url.call_args_list[1].args == (
            "https://x-access-token:secret-token@github.com/contributor/project.git",
        )
        assert checkout.remotes.origin.set_url.call_args_list[-1].args == (
            "https://github.com/contributor/project.git",
        )
        push.assert_called_once_with(refspec="HEAD:refs/heads/patchpilot/fix-issue-124-test", kill_after_timeout=30)
        push.return_value.raise_if_error.assert_called_once()
    upstream.create_pull.assert_called_once_with(
        title="Fix issue 124",
        body="Please review",
        head="contributor:patchpilot/fix-issue-124-test",
        base="main",
    )
    assert result == ("https://github.com/upstream/project/pull/7", 7)
