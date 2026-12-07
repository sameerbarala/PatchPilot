"""Tests for GitHub issue URL parsing and validation."""
import pytest
from app.integrations.github import GitHubClient


def test_parse_issue_url_valid():
    gh = GitHubClient()
    url = "https://github.com/psf/requests/issues/1234"
    repo_full_name, issue_num = gh.parse_issue_url(url)
    assert repo_full_name == "psf/requests"
    assert issue_num == 1234


def test_parse_issue_url_invalid():
    gh = GitHubClient()
    url = "https://github.com/psf/requests/pull/1234"
    repo_full_name, issue_num = gh.parse_issue_url(url)
    assert repo_full_name is None
    assert issue_num is None


def test_get_issue_details_requires_github_credentials():
    gh = GitHubClient(token="")
    with pytest.raises(RuntimeError, match="GITHUB_TOKEN"):
        gh.get_issue_details("psf/requests", 42)


def test_parse_issue_url_rejects_lookalike_hosts():
    gh = GitHubClient(token="")
    assert gh.parse_issue_url("https://evil.example/github.com/owner/repo/issues/42") == (None, None)


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://github.com/owner/repo", "owner/repo"),
        ("https://github.com/owner/repo.git", "owner/repo"),
        ("https://github.com/owner/repo.git/", "owner/repo"),
    ],
)
def test_parse_repository_url(url, expected):
    assert GitHubClient(token="").parse_repository_url(url) == expected


def test_parse_repository_url_rejects_clone_paths_and_lookalike_hosts():
    gh = GitHubClient(token="")
    assert gh.parse_repository_url("https://github.com/owner/repo/issues/12") is None
    assert gh.parse_repository_url("https://github.com.evil.example/owner/repo.git") is None
