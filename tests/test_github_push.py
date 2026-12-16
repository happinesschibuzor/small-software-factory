
import subprocess
from unittest.mock import patch

import pytest

from small_software_factory.github_client import (
    GitHubAPIError,
    GitHubClient,
)


def create_repository(tmp_path):
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / ".git").mkdir()
    return repository


def successful_git_result(command, stdout=""):
    return subprocess.CompletedProcess(
        command,
        0,
        stdout=stdout,
        stderr="",
    )


def test_push_rejects_empty_branch(tmp_path):
    client = GitHubClient(token="test-token")
    repository = create_repository(tmp_path)

    with pytest.raises(ValueError, match="Branch"):
        client.push_branch(
            str(repository),
            "test-user",
            "software-factory-test",
            "",
        )


def test_push_rejects_invalid_repository_path(tmp_path):
    client = GitHubClient(token="test-token")

    with pytest.raises(ValueError, match="Git repository"):
        client.push_branch(
            str(tmp_path / "missing"),
            "test-user",
            "software-factory-test",
            "factory/test-feature",
        )


def test_push_rejects_wrong_origin_remote(tmp_path):
    client = GitHubClient(token="test-token")
    repository = create_repository(tmp_path)

    def fake_run(command, **kwargs):
        if command[:2] == ["git", "check-ref-format"]:
            return successful_git_result(command)

        if command[-3:] == ["remote", "get-url", "origin"]:
            return successful_git_result(
                command,
                "https://github.com/another-user/another-repo.git",
            )

        raise AssertionError(f"Unexpected Git command: {command}")

    with (
        patch(
            "small_software_factory.github_client.subprocess.run",
            side_effect=fake_run,
        ),
        pytest.raises(GitHubAPIError, match="origin remote"),
    ):
        client.push_branch(
            str(repository),
            "test-user",
            "software-factory-test",
            "factory/test-feature",
        )


def test_push_rejects_missing_local_branch(tmp_path):
    client = GitHubClient(token="test-token")
    repository = create_repository(tmp_path)

    def fake_run(command, **kwargs):
        if command[:2] == ["git", "check-ref-format"]:
            return successful_git_result(command)

        if command[-3:] == ["remote", "get-url", "origin"]:
            return successful_git_result(
                command,
                "https://github.com/test-user/software-factory-test.git",
            )

        if command[-3:] == [
            "show-ref",
            "--verify",
            "refs/heads/factory/missing",
        ]:
            return subprocess.CompletedProcess(
                command,
                1,
                stdout="",
                stderr="Branch not found.",
            )

        raise AssertionError(f"Unexpected Git command: {command}")

    with (
        patch(
            "small_software_factory.github_client.subprocess.run",
            side_effect=fake_run,
        ),
        pytest.raises(GitHubAPIError, match="Branch not found"),
    ):
        client.push_branch(
            str(repository),
            "test-user",
            "software-factory-test",
            "factory/missing",
        )


def test_push_success(tmp_path):
    client = GitHubClient(token="test-token")
    repository = create_repository(tmp_path)

    def fake_run(command, **kwargs):
        if command[:2] == ["git", "check-ref-format"]:
            return successful_git_result(command)

        if command[-3:] == ["remote", "get-url", "origin"]:
            return successful_git_result(
                command,
                "https://github.com/test-user/software-factory-test.git",
            )

        if command[-3:] == [
            "show-ref",
            "--verify",
            "refs/heads/factory/test-feature",
        ]:
            return successful_git_result(command, "branch-ref")

        # Recognize the secure command:
        # git -c core.hooksPath=<temporary-directory> push ...
        if "push" in command:
            return successful_git_result(command, "branch pushed")

        raise AssertionError(f"Unexpected Git command: {command}")

    with patch(
        "small_software_factory.github_client.subprocess.run",
        side_effect=fake_run,
    ) as mock_run:
        result = client.push_branch(
            str(repository),
            "test-user",
            "software-factory-test",
            "factory/test-feature",
        )

    assert result["status"] == "success"
    assert result["pushed"] is True
    assert result["branch"] == "factory/test-feature"

    push_call = next(
        call
        for call in mock_run.call_args_list
        if "push" in call.args[0]
    )

    command = push_call.args[0]
    environment = push_call.kwargs["env"]

    assert command[0] == "git"
    assert "-c" in command
    assert any(
        argument.startswith("core.hooksPath=")
        for argument in command
    )
    assert command[command.index("push") + 1] == "--porcelain"
    assert "force" not in command
    assert "test-token" not in " ".join(command)

    assert environment["GIT_PASSWORD"] == "test-token"
    assert environment["GIT_TERMINAL_PROMPT"] == "0"


def test_push_timeout(tmp_path):
    client = GitHubClient(token="test-token")
    repository = create_repository(tmp_path)

    def fake_run(command, **kwargs):
        if command[:2] == ["git", "check-ref-format"]:
            return successful_git_result(command)

        if command[-3:] == ["remote", "get-url", "origin"]:
            return successful_git_result(
                command,
                "https://github.com/test-user/software-factory-test.git",
            )

        if command[-3:] == [
            "show-ref",
            "--verify",
            "refs/heads/factory/test-feature",
        ]:
            return successful_git_result(command, "branch-ref")

        raise subprocess.TimeoutExpired(command, 300)

    with (
        patch(
            "small_software_factory.github_client.subprocess.run",
            side_effect=fake_run,
        ),
        pytest.raises(GitHubAPIError, match="timed out"),
    ):
        client.push_branch(
            str(repository),
            "test-user",
            "software-factory-test",
            "factory/test-feature",
        )
