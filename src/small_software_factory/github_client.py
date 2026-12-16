
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from dotenv import load_dotenv

load_dotenv()

GITHUB_API_URL = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"
DEFAULT_TIMEOUT = 30
DEFAULT_CLONE_TIMEOUT = 300


class GitHubAPIError(Exception):
    """Raised when a GitHub API request fails."""

    def __init__(self, message: str, status_code: int | None = None):
        self.status_code = status_code
        super().__init__(message)


class GitHubClient:
    """Client for authenticating and interacting with GitHub."""

    def __init__(
        self,
        token: str | None = None,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        self.token = token or os.getenv("GITHUB_TOKEN")
        self.timeout = timeout

        if not self.token:
            raise ValueError(
                "GITHUB_TOKEN is missing. Add it to your .env file."
            )

        if not isinstance(self.timeout, int) or isinstance(self.timeout, bool):
            raise ValueError(  # noqa: TRY004 - Preserve the existing validation contract.
                "Timeout must be a positive integer."
            )

        if self.timeout <= 0:
            raise ValueError("Timeout must be a positive integer.")

    def _request(self, method, endpoint, data=None):
        if not endpoint.startswith("/") or endpoint.startswith("//"):
            raise ValueError("Invalid GitHub API endpoint.")

        url = f"{GITHUB_API_URL}{endpoint}"

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": "Small-Software-Factory",
        }

        body = None

        if data is not None:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = Request(
            url=url,
            data=body,
            headers=headers,
            method=method.upper(),
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                response_body = response.read()

                if not response_body:
                    return {}

                return json.loads(response_body.decode("utf-8"))

        except HTTPError as error:
            try:
                error_body = json.loads(error.read().decode("utf-8"))
                message = error_body.get(
                    "message",
                    "GitHub API request failed.",
                )
            except (json.JSONDecodeError, UnicodeDecodeError):
                message = "GitHub API request failed."

            raise GitHubAPIError(
                message=message,
                status_code=error.code,
            ) from None

        except URLError as error:
            raise GitHubAPIError(
                f"Could not connect to GitHub: {error.reason}"
            ) from None

        except TimeoutError:
            raise GitHubAPIError(
                "GitHub API request timed out."
            ) from None

        except json.JSONDecodeError:
            raise GitHubAPIError(
                "GitHub returned an invalid JSON response."
            ) from None

    def get_authenticated_user(self):
        return self._request(
            method="GET",
            endpoint="/user",
        )

    def get_repository(self, owner, repository):
        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("GitHub repository owner is required.")

        if not isinstance(repository, str) or not repository.strip():
            raise ValueError("GitHub repository name is required.")

        owner = quote(owner.strip(), safe="")
        repository = quote(repository.strip(), safe="")

        return self._request(
            method="GET",
            endpoint=f"/repos/{owner}/{repository}",
        )

    def check_repository_access(self, owner, repository):
        user = self.get_authenticated_user()
        repo = self.get_repository(owner, repository)

        permissions = repo.get("permissions", {})

        return {
            "authenticated": True,
            "username": user.get("login"),
            "repository": repo.get("full_name"),
            "private": repo.get("private"),
            "accessible": True,
            "permissions": {
                "admin": permissions.get("admin", False),
                "maintain": permissions.get("maintain", False),
                "push": permissions.get("push", False),
                "triage": permissions.get("triage", False),
                "pull": permissions.get("pull", False),
            },
        }

    def _create_askpass(self, directory: Path):
        """Create a temporary Git credential helper."""

        askpass_python = directory / "askpass.py"

        askpass_python.write_text(
            """
import os
import sys

prompt = sys.argv[1].lower() if len(sys.argv) > 1 else ""

if "username" in prompt:
    print(os.environ["GIT_USERNAME"])
else:
    print(os.environ["GIT_PASSWORD"])
""".lstrip(),
            encoding="utf-8",
        )

        if os.name == "nt":
            askpass_command = directory / "askpass.cmd"

            askpass_command.write_text(
                "@echo off\r\n"
                f'"{sys.executable}" '
                f'"{askpass_python}" "%~1"\r\n',
                encoding="utf-8",
            )

        else:
            askpass_command = directory / "askpass"

            askpass_command.write_text(
                f"#!{sys.executable}\n"
                f"exec {sys.executable!r} "
                f"{str(askpass_python)!r} \"$@\"\n",
                encoding="utf-8",
            )

            askpass_command.chmod(0o700)

        return askpass_command

    def _authenticated_git_environment(self, askpass_command):
        environment = os.environ.copy()

        environment["GIT_USERNAME"] = "x-access-token"
        environment["GIT_PASSWORD"] = self.token
        environment["GIT_TERMINAL_PROMPT"] = "0"
        environment["GIT_ASKPASS"] = str(askpass_command)

        return environment

    def _run_git(
        self,
        command: list[str],
        timeout: int,
        environment=None,
        cwd=None,
    ):
        try:
            return subprocess.run(
                command,
                cwd=cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=environment,
                check=False,
            )

        except subprocess.TimeoutExpired:
            raise GitHubAPIError(
                "Git operation timed out."
            ) from None

        except OSError as error:
            raise GitHubAPIError(
                f"Could not execute Git: {error}"
            ) from None

    def clone_repository(
        self,
        owner: str,
        repository: str,
        destination: str,
        branch: str | None = None,
        timeout: int = DEFAULT_CLONE_TIMEOUT,
    ) -> dict[str, Any]:

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not isinstance(repository, str) or not repository.strip():
            raise ValueError("Repository name is required.")

        owner = owner.strip()
        repository = repository.strip()

        if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
            raise ValueError("Invalid GitHub owner name.")

        if not re.fullmatch(r"[A-Za-z0-9._-]+", repository):
            raise ValueError("Invalid GitHub repository name.")

        if branch is not None and (
            not isinstance(branch, str)
            or not branch.strip()
            or branch.startswith("-")
            or "\x00" in branch
        ):
            raise ValueError("Invalid branch name.")

        if (
            not isinstance(timeout, int)
            or isinstance(timeout, bool)
            or timeout <= 0
        ):
            raise ValueError(
                "Clone timeout must be a positive integer."
            )

        if not isinstance(destination, str) or not destination.strip():
            raise ValueError("Clone destination is required.")

        target = Path(destination).expanduser().resolve()

        if target.exists():
            if not target.is_dir():
                raise ValueError(
                    "Clone destination exists and is not a directory."
                )

            if any(target.iterdir()):
                raise ValueError(
                    "Clone destination must be empty."
                )
        else:
            target.parent.mkdir(parents=True, exist_ok=True)

        clone_url = (
            f"https://github.com/{owner}/{repository}.git"
        )

        with tempfile.TemporaryDirectory(
            prefix="software-factory-git-"
        ) as temporary_directory:

            temp_path = Path(temporary_directory)
            askpass_command = self._create_askpass(temp_path)

            environment = self._authenticated_git_environment(
                askpass_command
            )

            command = ["git", "clone"]

            if branch:
                command.extend(["--branch", branch])

            command.extend([
                "--",
                clone_url,
                str(target),
            ])

            try:
                result = self._run_git(
                    command,
                    timeout=timeout,
                    environment=environment,
                )

            except GitHubAPIError:
                shutil.rmtree(target, ignore_errors=True)
                raise

            if result.returncode != 0:
                shutil.rmtree(target, ignore_errors=True)

                raise GitHubAPIError(
                    result.stderr.strip()
                    or "Git repository cloning failed."
                )

        if not (target / ".git").exists():
            shutil.rmtree(target, ignore_errors=True)

            raise GitHubAPIError(
                "Git clone completed without creating a repository."
            )

        return {
            "status": "success",
            "repository": f"{owner}/{repository}",
            "destination": str(target),
            "branch": branch,
            "cloned": True,
        }

    def push_branch(
        self,
        repository_path: str,
        owner: str,
        repository: str,
        branch: str,
        timeout: int = DEFAULT_CLONE_TIMEOUT,
    ) -> dict[str, Any]:
        """
        Push an existing local branch to the verified GitHub origin.

        Uses a normal, non-force push.
        """

        if not isinstance(repository_path, str) or not repository_path.strip():
            raise ValueError("Repository path is required.")

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("GitHub owner is required.")

        if not isinstance(repository, str) or not repository.strip():
            raise ValueError("GitHub repository name is required.")

        if not isinstance(branch, str) or not branch.strip():
            raise ValueError("Branch name is required.")

        if (
            not isinstance(timeout, int)
            or isinstance(timeout, bool)
            or timeout <= 0
        ):
            raise ValueError("Push timeout must be a positive integer.")

        owner = owner.strip()
        repository = repository.strip()
        branch = branch.strip()

        if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
            raise ValueError("Invalid GitHub owner name.")

        if not re.fullmatch(r"[A-Za-z0-9._-]+", repository):
            raise ValueError("Invalid GitHub repository name.")

        if branch.startswith("-") or "\x00" in branch:
            raise ValueError("Invalid branch name.")

        root = Path(repository_path).expanduser().resolve()

        if not root.is_dir() or not (root / ".git").exists():
            raise ValueError(
                "The supplied path is not a Git repository."
            )

        def run_local_git(*arguments):
            result = self._run_git(
                ["git", *arguments],
                timeout=timeout,
                cwd=str(root),
            )

            if result.returncode != 0:
                raise GitHubAPIError(
                    result.stderr.strip()
                    or "Local Git validation failed."
                )

            return result.stdout.strip()

        run_local_git("check-ref-format", "--branch", branch)

        remote_url = run_local_git(
            "remote",
            "get-url",
            "origin",
        )

        expected_https = (
            f"https://github.com/{owner}/{repository}.git"
        )

        expected_https_without_suffix = (
            f"https://github.com/{owner}/{repository}"
        )

        expected_ssh = (
            f"git@github.com:{owner}/{repository}.git"
        )

        expected_ssh_without_suffix = (
            f"git@github.com:{owner}/{repository}"
        )

        allowed_remotes = {
            expected_https,
            expected_https_without_suffix,
            expected_ssh,
            expected_ssh_without_suffix,
        }

        if remote_url not in allowed_remotes:
            raise GitHubAPIError(
                "The origin remote does not match the expected "
                f"GitHub repository {owner}/{repository}."
            )

        run_local_git(
            "show-ref",
            "--verify",
            f"refs/heads/{branch}",
        )

        with tempfile.TemporaryDirectory(
            prefix="software-factory-push-"
        ) as temporary_directory:

            askpass_command = self._create_askpass(
                Path(temporary_directory)
            )

            environment = self._authenticated_git_environment(
                askpass_command
            )

            result = self._run_git(
                [
                    "git",
                    "push",
                    "--porcelain",
                    "origin",
                    f"refs/heads/{branch}:refs/heads/{branch}",
                ],
                timeout=timeout,
                environment=environment,
                cwd=str(root),
            )

        if result.returncode != 0:
            raise GitHubAPIError(
                result.stderr.strip()
                or result.stdout.strip()
                or "GitHub branch push failed."
            )

        return {
            "status": "success",
            "repository": f"{owner}/{repository}",
            "branch": branch,
            "remote": "origin",
            "pushed": True,
            "output": result.stdout.strip(),
        }

    def create_pull_request(
        self,
        owner: str,
        repository: str,
        head: str,
        base: str,
        title: str,
        body: str = "",
        draft: bool = False,
        maintainer_can_modify: bool = True,
    ) -> dict[str, Any]:
        """Create a GitHub pull request from a feature branch."""

        values = {
            "owner": owner,
            "repository": repository,
            "head": head,
            "base": base,
            "title": title,
        }

        for field, value in values.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"{field} must be a non-empty string."
                )

        if not isinstance(body, str):
            raise ValueError(  # noqa: TRY004 - Preserve the existing validation contract.
                "body must be a string."
            )

        if not isinstance(draft, bool):
            raise ValueError(  # noqa: TRY004 - Preserve the existing validation contract.
                "draft must be a boolean."
            )

        if not isinstance(maintainer_can_modify, bool):
            raise ValueError(  # noqa: TRY004 - Preserve the existing validation contract.
                "maintainer_can_modify must be a boolean."
            )

        owner = owner.strip()
        repository = repository.strip()
        head = head.strip()
        base = base.strip()
        title = title.strip()

        if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
            raise ValueError("Invalid GitHub owner.")

        if not re.fullmatch(r"[A-Za-z0-9._-]+", repository):
            raise ValueError("Invalid GitHub repository name.")

        payload = {
            "title": title,
            "head": head,
            "base": base,
            "body": body,
            "draft": draft,
            "maintainer_can_modify": maintainer_can_modify,
        }

        response = self._request(
            method="POST",
            endpoint=f"/repos/{owner}/{repository}/pulls",
            data=payload,
        )

        return {
            "status": "success",
            "repository": f"{owner}/{repository}",
            "number": response.get("number"),
            "title": response.get("title"),
            "state": response.get("state"),
            "draft": response.get("draft"),
            "head": response.get("head", {}).get("ref", head),
            "base": response.get("base", {}).get("ref", base),
            "url": response.get("html_url"),
            "created": True,
        }
