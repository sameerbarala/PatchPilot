from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.integrations.github import GitHubClient


class UnsliceablePages:
    """Mimic paginated API results that support iteration but not slicing."""

    def __init__(self, values=()):
        self.values = list(values)

    def __iter__(self):
        return iter(self.values)

    def __getitem__(self, key):
        raise IndexError("list index out of range")


def client_with_issue(comments):
    issue = SimpleNamespace(
        pull_request=None,
        title="Fix subtraction",
        body="subtract returns the sum",
        get_comments=Mock(return_value=comments),
    )
    repo = SimpleNamespace(get_issue=Mock(return_value=issue))
    github = Mock()
    github.get_repo.return_value = repo

    client = GitHubClient(token="test-token")
    client._gh = github
    return client


def test_issue_details_handles_empty_paginated_comments():
    client = client_with_issue(UnsliceablePages())

    result = client.get_issue_details("owner/repo", 1)

    assert result == {
        "title": "Fix subtraction",
        "body": "subtract returns the sum",
        "comments": [],
    }


def test_issue_details_reads_only_first_five_paginated_comments():
    comments = UnsliceablePages(SimpleNamespace(body=f"comment {i}") for i in range(8))
    client = client_with_issue(comments)

    result = client.get_issue_details("owner/repo", 1)

    assert result["comments"] == [f"comment {i}" for i in range(5)]


@pytest.mark.parametrize("items", [[], [SimpleNamespace(
    number=1,
    title="Fix subtraction",
    body="",
    html_url="https://github.com/owner/repo/issues/1",
    pull_request=None,
)]])
def test_list_open_issues_iterates_paginated_results_without_slicing(items):
    repo = SimpleNamespace(full_name="owner/repo", get_issues=Mock(return_value=UnsliceablePages(items)))
    github = Mock()
    github.get_repo.return_value = repo
    client = GitHubClient(token="test-token")
    client._gh = github

    result = client.list_open_issues("owner/repo")

    assert len(result) == len(items)
