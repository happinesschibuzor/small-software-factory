
from unittest.mock import patch

import pytest

from small_software_factory.github_client import (
    GitHubAPIError,
    GitHubClient,
)


def test_github_client_requires_token():
    with (
        patch.dict("os.environ", {}, clear=True),
        pytest.raises(ValueError, match="GITHUB_TOKEN"),
    ):
        GitHubClient()


def test_get_authenticated_user():
    client = GitHubClient(token="test-token")

    expected_user = {
        "login": "test-user",
        "id": 12345,
    }

    with patch.object(
        client,
        "_request",
        return_value=expected_user,
    ) as mock_request:
        result = client.get_authenticated_user()

    assert result == expected_user

    mock_request.assert_called_once_with(
        method="GET",
        endpoint="/user",
    )


def test_get_repository():
    client = GitHubClient(token="test-token")

    expected_repository = {
        "full_name": "test-user/software-factory-test",
        "private": True,
    }

    with patch.object(
        client,
        "_request",
        return_value=expected_repository,
    ) as mock_request:
        result = client.get_repository(
            owner="test-user",
            repository="software-factory-test",
        )

    assert result == expected_repository

    mock_request.assert_called_once_with(
        method="GET",
        endpoint="/repos/test-user/software-factory-test",
    )


def test_get_repository_rejects_empty_owner():
    client = GitHubClient(token="test-token")

    with pytest.raises(ValueError, match="owner"):
        client.get_repository(
            owner="",
            repository="software-factory-test",
        )


def test_get_repository_rejects_empty_name():
    client = GitHubClient(token="test-token")

    with pytest.raises(ValueError, match="name"):
        client.get_repository(
            owner="test-user",
            repository="",
        )


def test_check_repository_access():
    client = GitHubClient(token="test-token")

    user = {"login": "test-user"}

    repository = {
        "full_name": "test-user/software-factory-test",
        "private": True,
        "permissions": {
            "admin": False,
            "push": True,
            "pull": True,
        },
    }

    with (
        patch.object(
            client,
            "get_authenticated_user",
            return_value=user,
        ),
        patch.object(
            client,
            "get_repository",
            return_value=repository,
        ),
    ):
        result = client.check_repository_access(
            owner="test-user",
            repository="software-factory-test",
        )

    assert result["authenticated"] is True
    assert result["accessible"] is True
    assert result["username"] == "test-user"
    assert result["permissions"]["push"] is True


def test_github_api_error():
    error = GitHubAPIError(
        message="Not Found",
        status_code=404,
    )

    assert str(error) == "Not Found"
    assert error.status_code == 404
