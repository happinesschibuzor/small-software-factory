
from unittest.mock import patch

import pytest

from small_software_factory.github_client import GitHubClient


@pytest.fixture
def client():
    return GitHubClient(token="test-token")


def test_create_pull_request_success(client):
    github_response = {
        "number": 12,
        "title": "Add employee support feature",
        "state": "open",
        "draft": False,
        "html_url": "https://github.com/test-user/test-repo/pull/12",
        "head": {"ref": "factory/employee-support"},
        "base": {"ref": "main"},
    }

    with patch.object(
        client,
        "_request",
        return_value=github_response,
    ) as mock_request:

        result = client.create_pull_request(
            owner="test-user",
            repository="test-repo",
            head="factory/employee-support",
            base="main",
            title="Add employee support feature",
            body="Implements employee support functionality.",
        )

    assert result["status"] == "success"
    assert result["number"] == 12
    assert result["created"] is True
    assert result["head"] == "factory/employee-support"
    assert result["base"] == "main"

    mock_request.assert_called_once_with(
        method="POST",
        endpoint="/repos/test-user/test-repo/pulls",
        data={
            "title": "Add employee support feature",
            "head": "factory/employee-support",
            "base": "main",
            "body": "Implements employee support functionality.",
            "draft": False,
            "maintainer_can_modify": True,
        },
    )


def test_create_draft_pull_request(client):
    response = {
        "number": 13,
        "title": "Draft feature",
        "state": "open",
        "draft": True,
        "html_url": "https://github.com/test-user/test-repo/pull/13",
        "head": {"ref": "factory/draft-feature"},
        "base": {"ref": "main"},
    }

    with patch.object(
        client,
        "_request",
        return_value=response,
    ):
        result = client.create_pull_request(
            owner="test-user",
            repository="test-repo",
            head="factory/draft-feature",
            base="main",
            title="Draft feature",
            draft=True,
        )

    assert result["draft"] is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("owner", ""),
        ("repository", ""),
        ("head", ""),
        ("base", ""),
        ("title", ""),
    ],
)
def test_create_pull_request_rejects_empty_values(
    client,
    field,
    value,
):
    arguments = {
        "owner": "test-user",
        "repository": "test-repo",
        "head": "factory/feature",
        "base": "main",
        "title": "Add feature",
    }

    arguments[field] = value

    with pytest.raises(ValueError):
        client.create_pull_request(**arguments)


def test_create_pull_request_rejects_invalid_owner(client):
    with pytest.raises(ValueError, match="owner"):
        client.create_pull_request(
            owner="invalid/owner",
            repository="test-repo",
            head="factory/feature",
            base="main",
            title="Add feature",
        )


def test_create_pull_request_rejects_invalid_draft_type(client):
    with pytest.raises(ValueError, match="draft"):
        client.create_pull_request(
            owner="test-user",
            repository="test-repo",
            head="factory/feature",
            base="main",
            title="Add feature",
            draft="yes",
        )


def test_create_pull_request_rejects_invalid_body_type(client):
    with pytest.raises(ValueError, match="body"):
        client.create_pull_request(
            owner="test-user",
            repository="test-repo",
            head="factory/feature",
            base="main",
            title="Add feature",
            body=None,
        )
