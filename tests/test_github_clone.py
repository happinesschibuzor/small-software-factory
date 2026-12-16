
import subprocess
from unittest.mock import patch

import pytest

from small_software_factory.github_client import (
    GitHubAPIError,
    GitHubClient,
)


def test_clone_rejects_empty_owner(tmp_path):
    client = GitHubClient(token="test-token")

    with pytest.raises(ValueError, match="owner"):
        client.clone_repository(
            "",
            "software-factory-test",
            str(tmp_path / "repo"),
        )


def test_clone_rejects_empty_repository(tmp_path):
    client = GitHubClient(token="test-token")

    with pytest.raises(ValueError, match="name"):
        client.clone_repository(
            "test-user",
            "",
            str(tmp_path / "repo"),
        )


def test_clone_rejects_invalid_owner(tmp_path):
    client = GitHubClient(token="test-token")

    with pytest.raises(ValueError, match="Invalid"):
        client.clone_repository(
            "../attacker",
            "software-factory-test",
            str(tmp_path / "repo"),
        )


def test_clone_rejects_nonempty_destination(tmp_path):
    client = GitHubClient(token="test-token")

    destination = tmp_path / "repo"
    destination.mkdir()

    (destination / "existing.txt").write_text(
        "existing",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="empty"):
        client.clone_repository(
            "test-user",
            "software-factory-test",
            str(destination),
        )


def test_clone_success(tmp_path):
    client = GitHubClient(token="test-token")

    destination = tmp_path / "repo"

    def fake_subprocess_run(command, **kwargs):
        destination.mkdir()
        (destination / ".git").mkdir()

        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="",
            stderr="",
        )

    with patch(
        "small_software_factory.github_client.subprocess.run",
        side_effect=fake_subprocess_run,
    ) as mock_run:

        result = client.clone_repository(
            "test-user",
            "software-factory-test",
            str(destination),
        )

    assert result["status"] == "success"
    assert result["cloned"] is True

    assert (
        result["repository"]
        == "test-user/software-factory-test"
    )

    command = mock_run.call_args.args[0]
    environment = mock_run.call_args.kwargs["env"]

    assert (
        "https://github.com/test-user/software-factory-test.git"
        in command
    )

    assert "test-token" not in " ".join(command)

    assert environment["GIT_PASSWORD"] == "test-token"
    assert environment["GIT_TERMINAL_PROMPT"] == "0"


def test_clone_failure_cleans_destination(tmp_path):
    client = GitHubClient(token="test-token")

    destination = tmp_path / "repo"

    def fake_subprocess_run(command, **kwargs):
        destination.mkdir()

        return subprocess.CompletedProcess(
            args=command,
            returncode=128,
            stdout="",
            stderr="Repository not found.",
        )

    with patch(
        "small_software_factory.github_client.subprocess.run",
        side_effect=fake_subprocess_run,
    ), pytest.raises(
        GitHubAPIError,
        match="Repository not found",
    ):
        client.clone_repository(
            "test-user",
            "software-factory-test",
            str(destination),
        )

    assert not destination.exists()


def test_clone_failure_redacts_token(tmp_path):
    client = GitHubClient(token="secret-test-token")

    destination = tmp_path / "repo"

    def fake_subprocess_run(command, **kwargs):
        destination.mkdir()

        return subprocess.CompletedProcess(
            args=command,
            returncode=128,
            stdout="",
            stderr="Authentication failed: secret-test-token",
        )

    with patch(
        "small_software_factory.github_client.subprocess.run",
        side_effect=fake_subprocess_run,
    ), pytest.raises(GitHubAPIError) as error:
        client.clone_repository(
            "test-user",
            "software-factory-test",
            str(destination),
        )

    assert "Authentication failed" in str(error.value)
    assert "secret-test-token" not in str(error.value)
    assert "[REDACTED]" in str(error.value)
    assert not destination.exists()
