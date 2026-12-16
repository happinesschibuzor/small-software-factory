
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
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from dotenv import load_dotenv

load_dotenv()

GITHUB_API_URL = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"
DEFAULT_TIMEOUT = 30
DEFAULT_CLONE_TIMEOUT = 300

PROTECTED_BRANCHES = {
    "main",
    "master",
    "develop",
}

PROTECTED_BRANCH_PREFIXES = ("release/",)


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

        if not isinstance(self.token, str) or not self.token.strip():
            raise ValueError(
                "GITHUB_TOKEN is missing. Add it to your .env file."
            )

        self.token = self.token.strip()

        if not isinstance(self.timeout, int) or isinstance(self.timeout, bool):
            raise ValueError(  # noqa: TRY004
                "Timeout must be a positive integer."
            )

        if self.timeout <= 0:
            raise ValueError("Timeout must be a positive integer.")

    @staticmethod
    def is_protected_branch(branch_name: str) -> bool:
        """Return whether automated pushes are blocked on a branch."""

        if not isinstance(branch_name, str):
            return False

        return (
            branch_name in PROTECTED_BRANCHES
            or any(
                branch_name.startswith(prefix)
                for prefix in PROTECTED_BRANCH_PREFIXES
            )
        )

    @staticmethod
    def _validate_owner(owner: str) -> str:
        """Validate a GitHub owner name."""

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("GitHub repository owner is required.")

        owner = owner.strip()

        if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
            raise ValueError("Invalid GitHub owner name.")

        return owner

    @staticmethod
    def _validate_repository(repository: str) -> str:
        """Validate a GitHub repository name."""

        if not isinstance(repository, str) or not repository.strip():
            raise ValueError("GitHub repository name is required.")

        repository = repository.strip()

        if not re.fullmatch(r"[A-Za-z0-9._-]+", repository):
            raise ValueError("Invalid GitHub repository name.")

        return repository

    @staticmethod
    def _validate_timeout(timeout: int, label: str) -> None:
        """Validate a timeout value."""

        if (
            not isinstance(timeout, int)
            or isinstance(timeout, bool)
            or timeout <= 0
        ):
            raise ValueError(
                f"{label} timeout must be a positive integer."
            )

    @staticmethod
    def _validate_branch_name(branch: str) -> str:
        """Validate a Git branch name using Git itself."""

        if not isinstance(branch, str) or not branch.strip():
            raise ValueError("Branch name is required.")

        branch = branch.strip()

        if "\x00" in branch:
            raise ValueError("Invalid branch name.")

        try:
            result = subprocess.run(
                ["git", "check-ref-format", "--branch", branch],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError(
                "Could not validate the Git branch name."
            ) from None

        if result.returncode != 0:
            raise ValueError("Invalid Git branch name.")

        return branch

    @staticmethod
    def _validate_api_endpoint(endpoint: str) -> str:
        """Reject unsafe or malformed API endpoints."""

        if not isinstance(endpoint, str) or not endpoint:
            raise ValueError("Invalid GitHub API endpoint.")

        if (
            not endpoint.startswith("/")
            or endpoint.startswith("//")
            or any(ord(char) < 32 or ord(char) == 127 for char in endpoint)
        ):
            raise ValueError("Invalid GitHub API endpoint.")

        parsed = urlsplit(endpoint)

        if (
            parsed.scheme
            or parsed.netloc
            or parsed.query
            or parsed.fragment
            or any(part in {".", ".."} for part in parsed.path.split("/"))
        ):
            raise ValueError("Invalid GitHub API endpoint.")

        return endpoint

    def _request(self, method, endpoint, data=None):
        """Send an authenticated GitHub API request."""

        endpoint = self._validate_api_endpoint(endpoint)

        if not isinstance(method, str) or not method.strip():
            raise ValueError("HTTP method is required.")

        method = method.upper()

        if method not in {"GET", "POST", "PATCH", "PUT", "DELETE"}:
            raise ValueError("Unsupported GitHub API method.")

        url = f"{GITHUB_API_URL}{endpoint}"

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": "Small-Software-Factory",
        }

        body = None

        if data is not None:
            try:
                body = json.dumps(data).encode("utf-8")
            except (TypeError, ValueError):
                raise ValueError(
                    "GitHub API request data must be JSON serializable."
                ) from None

            headers["Content-Type"] = "application/json"

        request = Request(
            url=url,
            data=body,
            headers=headers,
            method=method,
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                response_body = response.read()

                if not response_body:
                    return {}

                result = json.loads(response_body.decode("utf-8"))

                if not isinstance(result, dict):
                    raise GitHubAPIError(
                        "GitHub returned an unexpected response format."
                    )

                return result

        except HTTPError as error:
            try:
                error_body = json.loads(error.read().decode("utf-8"))

                message = (
                    error_body.get(
                        "message",
                        "GitHub API request failed.",
                    )
                    if isinstance(error_body, dict)
                    else "GitHub API request failed."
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

        except (json.JSONDecodeError, UnicodeDecodeError):
            raise GitHubAPIError(
                "GitHub returned an invalid JSON response."
            ) from None

    def get_authenticated_user(self):
        """Return the authenticated GitHub user."""

        return self._request(
            method="GET",
            endpoint="/user",
        )

    def get_repository(self, owner, repository):
        """Retrieve repository information."""

        owner = self._validate_owner(owner)
        repository = self._validate_repository(repository)

        owner = quote(owner, safe="")
        repository = quote(repository, safe="")

        return self._request(
            method="GET",
            endpoint=f"/repos/{owner}/{repository}",
        )

    def check_repository_access(self, owner, repository):
        """Check authentication and repository permissions."""

        user = self.get_authenticated_user()
        repo = self.get_repository(owner, repository)

        permissions = repo.get("permissions", {})

        if not isinstance(permissions, dict):
            permissions = {}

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
        """Create an environment for authenticated Git operations."""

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
        """Run a Git command with bounded execution time."""

        self._validate_timeout(timeout, "Git operation")

        if (
            not isinstance(command, list)
            or not command
            or any(
                not isinstance(argument, str)
                or "\x00" in argument
                for argument in command
            )
        ):
            raise ValueError("Invalid Git command.")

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

    def _clean_failed_clone(
        self,
        target: Path,
        destination_existed: bool,
    ) -> None:
        """Clean up a failed clone without leaving partial repository data."""

        if not target.exists():
            return

        if not destination_existed:
            shutil.rmtree(target, ignore_errors=True)
            return

        for child in target.iterdir():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child, ignore_errors=True)
            else:
                try:
                    child.unlink()
                except OSError:
                    pass

    def clone_repository(
        self,
        owner: str,
        repository: str,
        destination: str,
        branch: str | None = None,
        timeout: int = DEFAULT_CLONE_TIMEOUT,
    ) -> dict[str, Any]:
        """Clone a GitHub repository using temporary authentication."""

        owner = self._validate_owner(owner)
        repository = self._validate_repository(repository)
        self._validate_timeout(timeout, "Clone")

        if not isinstance(destination, str) or not destination.strip():
            raise ValueError("Clone destination is required.")

        if branch is not None:
            branch = self._validate_branch_name(branch)

        target = Path(destination).expanduser().resolve()
        destination_existed = target.exists()

        if destination_existed:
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

        clone_url = f"https://github.com/{owner}/{repository}.git"

        try:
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

                result = self._run_git(
                    command,
                    timeout=timeout,
                    environment=environment,
                )

                if result.returncode != 0:
                    detail = (
                        result.stderr.strip()
                        or result.stdout.strip()
                        or "Unknown Git error."
                    )

                    # Never include the authentication token in an error.
                    detail = detail.replace(self.token, "[REDACTED]")

                    raise GitHubAPIError(
                        f"Git repository cloning failed: {detail}"
                    )

            if not (target / ".git").exists():
                raise GitHubAPIError(
                    "Git clone completed without creating a repository."
                )

        except Exception:
            self._clean_failed_clone(
                target,
                destination_existed,
            )
            raise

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
        Push a local feature branch to the verified GitHub origin.

        Protected branches are rejected.
        Force pushes are never used.
        Repository-controlled pre-push hooks are disabled.
        """

        if not isinstance(repository_path, str) or not repository_path.strip():
            raise ValueError("Repository path is required.")

        owner = self._validate_owner(owner)
        repository = self._validate_repository(repository)
        branch = self._validate_branch_name(branch)
        self._validate_timeout(timeout, "Push")

        if self.is_protected_branch(branch):
            raise GitHubAPIError(
                f"Automated pushes are blocked on protected branch: {branch}"
            )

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

            temp_path = Path(temporary_directory)
            askpass_command = self._create_askpass(temp_path)

            environment = self._authenticated_git_environment(
                askpass_command
            )

            # An empty hooks directory prevents repository-controlled
            # pre-push hooks from executing during automated pushes.
            empty_hooks = temp_path / "empty-hooks"
            empty_hooks.mkdir()

            result = self._run_git(
                [
                    "git",
                    "-c",
                    f"core.hooksPath={empty_hooks}",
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
            detail = (
                result.stderr.strip()
                or result.stdout.strip()
                or "Unknown Git push error."
            )
            detail = detail.replace(self.token, "[REDACTED]")

            raise GitHubAPIError(
                f"GitHub branch push failed: {detail}"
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
        """
        Create a pull request from a feature branch.

        Protected branches may be PR targets, but cannot be PR source
        branches for automated pull-request creation.
        """

        owner = self._validate_owner(owner)
        repository = self._validate_repository(repository)

        if not isinstance(head, str) or not head.strip():
            raise ValueError("head must be a non-empty string.")

        if not isinstance(base, str) or not base.strip():
            raise ValueError("base must be a non-empty string.")

        if not isinstance(title, str) or not title.strip():
            raise ValueError("title must be a non-empty string.")

        if not isinstance(body, str):
            raise ValueError("body must be a string.")  # noqa: TRY004

        if not isinstance(draft, bool):
            raise ValueError("draft must be a boolean.")  # noqa: TRY004

        if not isinstance(maintainer_can_modify, bool):
            raise ValueError(  # noqa: TRY004
                "maintainer_can_modify must be a boolean."
            )

        head = head.strip()
        base = self._validate_branch_name(base)
        title = title.strip()

        # GitHub supports "owner:branch" when creating a PR from a fork.
        if ":" in head:
            head_owner, head_branch = head.split(":", 1)
            head_owner = self._validate_owner(head_owner)
            head_branch = self._validate_branch_name(head_branch)

            if self.is_protected_branch(head_branch):
                raise GitHubAPIError(
                    "Automated pull requests cannot use a protected "
                    f"source branch: {head_branch}"
                )

            head = f"{head_owner}:{head_branch}"
        else:
            head = self._validate_branch_name(head)

            if self.is_protected_branch(head):
                raise GitHubAPIError(
                    "Automated pull requests cannot use a protected "
                    f"source branch: {head}"
                )

        if ":" not in head and head == base:
            raise ValueError(
                "Pull request source and target branches must be different."
            )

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
            endpoint=(
                f"/repos/{quote(owner, safe='')}/"
                f"{quote(repository, safe='')}/pulls"
            ),
            data=payload,
        )

        response_head = response.get("head")
        response_base = response.get("base")

        if not isinstance(response_head, dict):
            response_head = {}

        if not isinstance(response_base, dict):
            response_base = {}

        return {
            "status": "success",
            "repository": f"{owner}/{repository}",
            "number": response.get("number"),
            "title": response.get("title"),
            "state": response.get("state"),
            "draft": response.get("draft"),
            "head": response_head.get("ref", head),
            "base": response_base.get("ref", base),
            "url": response.get("html_url"),
            "created": True,
        }

