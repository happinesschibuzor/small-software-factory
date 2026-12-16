
import json
import math
import os
import shutil
import tempfile
from pathlib import Path
from typing import ClassVar

import docker


class DockerSandbox:
    """Run repository commands inside a restricted Docker container."""

    IGNORED_PATTERNS: ClassVar[list[str]] = [
        ".git",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "node_modules",
        ".env",
        ".env.*",
        "*.pem",
        "*.key",
        "*.p12",
        "*.pfx",
    ]

    def __init__(
        self,
        image: str = "software-factory-python:latest",
        memory_limit: str = "512m",
        cpu_limit: float = 1.0,
        timeout: int = 300,
    ) -> None:
        if not isinstance(memory_limit, str) or not memory_limit.strip():
            raise ValueError("Memory limit must be a non-empty string.")

        if (
            isinstance(cpu_limit, bool)
            or not isinstance(cpu_limit, (int, float))
            or not math.isfinite(cpu_limit)
            or cpu_limit <= 0
        ):
            raise ValueError("CPU limit must be a finite number greater than zero.")

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, int)
            or timeout <= 0
        ):
            raise ValueError("Timeout must be a positive integer.")

        self.client = docker.from_env()
        self.image = image
        self.memory_limit = memory_limit
        self.cpu_limit = float(cpu_limit)
        self.timeout = timeout

        self.workspace: Path | None = None
        self.container = None

    @staticmethod
    def _reject_workspace_symlinks(workspace: Path) -> None:
        """
        Reject symbolic links in the copied workspace.

        copytree uses symlinks=True so that external symlink targets
        are never followed while copying repository contents.
        """

        for current_root, directories, files in os.walk(
            workspace,
            followlinks=False,
        ):
            root_path = Path(current_root)

            for name in directories + files:
                candidate = root_path / name

                if candidate.is_symlink():
                    raise ValueError(
                        f"Symbolic links are not allowed in the "
                        f"workspace: {candidate}"
                    )

    @staticmethod
    def _make_workspace_container_accessible(
        workspace: Path,
    ) -> None:
        """
        Set permissions on the temporary workspace.

        On POSIX systems, the container runs with the host user's
        numeric UID/GID, allowing owner-only workspace permissions.

        Windows does not provide equivalent POSIX permission semantics
        through chmod, so permissive mode bits are retained for Docker
        Desktop bind-mount compatibility.
        """

        if os.name == "nt":
            directory_mode = 0o777
            file_mode = 0o666
        else:
            directory_mode = 0o700
            file_mode = 0o600

        for current_root, directories, files in os.walk(
            workspace,
            followlinks=False,
        ):
            root_path = Path(current_root)
            os.chmod(root_path, directory_mode)

            for directory in directories:
                directory_path = root_path / directory

                if directory_path.is_symlink():
                    raise ValueError(
                        "Symbolic links are not allowed in the workspace."
                    )

                os.chmod(directory_path, directory_mode)

            for filename in files:
                file_path = root_path / filename

                if file_path.is_symlink():
                    raise ValueError(
                        "Symbolic links are not allowed in the workspace."
                    )

                current_mode = file_path.stat().st_mode
                executable_bits = (
                    0o111 if current_mode & 0o111 else 0
                )

                os.chmod(
                    file_path,
                    file_mode | executable_bits,
                )

    @staticmethod
    def _container_user() -> str:
        """Return the numeric user that owns the workspace."""

        if os.name == "nt":
            return "1000:1000"

        return f"{os.getuid()}:{os.getgid()}"

    def create_workspace(
        self,
        repository_path: str,
        preserve_git: bool = False,
    ) -> Path:
        """
        Create an isolated temporary copy of a repository.

        preserve_git=True copies Git metadata so that the original
        repository history and remotes are retained.

        Credentials and environment files remain excluded.
        """

        if self.workspace is not None:
            raise RuntimeError("A workspace has already been created.")

        if not isinstance(preserve_git, bool):
            raise TypeError("preserve_git must be a boolean.")

        source = Path(repository_path).expanduser().resolve()

        if not source.exists() or not source.is_dir():
            raise ValueError("Repository directory does not exist.")

        temporary_dir = Path(
            tempfile.mkdtemp(prefix="software-factory-")
        )

        workspace = temporary_dir / "repository"

        ignored_patterns = list(self.IGNORED_PATTERNS)

        if preserve_git:
            ignored_patterns.remove(".git")

        try:
            shutil.copytree(
                source,
                workspace,
                ignore=shutil.ignore_patterns(
                    *ignored_patterns
                ),
                symlinks=True,
            )

            self._reject_workspace_symlinks(workspace)

            if preserve_git:
                git_metadata = workspace / ".git"

                if not git_metadata.exists():
                    raise ValueError(
                        "Git metadata is missing. "
                        "Cannot preserve repository history."
                    )

            self._make_workspace_container_accessible(workspace)

        except Exception:
            shutil.rmtree(temporary_dir, ignore_errors=True)
            raise

        self.workspace = workspace
        return workspace

    def start_container(self) -> str:
        """Start a restricted Docker container."""

        if self.workspace is None:
            raise RuntimeError("Create a workspace first.")

        if self.container is not None:
            raise RuntimeError("A container is already running.")

        try:
            self.client.images.get(self.image)
            print(f"Using local Docker image: {self.image}")

        except docker.errors.ImageNotFound:
            print(f"Pulling Docker image: {self.image}")
            self.client.images.pull(self.image)

        self.container = self.client.containers.run(
            image=self.image,
            command=["sleep", "infinity"],
            detach=True,
            working_dir="/workspace",
            volumes={
                str(self.workspace): {
                    "bind": "/workspace",
                    "mode": "rw",
                }
            },
            mem_limit=self.memory_limit,
            nano_cpus=int(self.cpu_limit * 1_000_000_000),
            network_disabled=True,
            security_opt=["no-new-privileges:true"],
            cap_drop=["ALL"],
            user=self._container_user(),
            pids_limit=100,
            read_only=True,
            tmpfs={
                "/tmp": "rw,nosuid,nodev,size=64m,mode=1777",
            },
        )

        return self.container.id

    def execute(self, command: list[str]) -> dict:
        """Execute a command with actual timeout enforcement."""

        if self.container is None:
            raise RuntimeError("Container is not running.")

        if not isinstance(command, list) or not command:
            raise ValueError("Command must be a non-empty list.")

        if not all(
            isinstance(argument, str) and "\x00" not in argument
            for argument in command
        ):
            raise TypeError(
                "Every command argument must be a string without null bytes."
            )

        runner_script = r'''
import json
import os
import signal
import subprocess
import sys

command = json.loads(sys.argv[1])
timeout = float(sys.argv[2])

process = subprocess.Popen(
    command,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    start_new_session=True,
)

try:
    stdout, stderr = process.communicate(timeout=timeout)

    result = {
        "exit_code": process.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "timed_out": False,
    }

except subprocess.TimeoutExpired:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass

    stdout, stderr = process.communicate()

    result = {
        "exit_code": 124,
        "stdout": stdout or "",
        "stderr": (stderr or "") + "\nCommand exceeded its timeout.",
        "timed_out": True,
    }

print(json.dumps(result))
'''

        result = self.container.exec_run(
            [
                "python",
                "-c",
                runner_script,
                json.dumps(command),
                str(self.timeout),
            ],
            workdir="/workspace",
            demux=True,
        )

        stdout, stderr = result.output

        if result.exit_code != 0:
            error_message = (
                stderr.decode("utf-8", errors="replace")
                if stderr
                else "Unknown Docker execution error."
            )

            raise RuntimeError(
                f"Docker execution failed: {error_message}"
            )

        if not stdout:
            raise RuntimeError("Docker returned no execution result.")

        try:
            execution_result = json.loads(
                stdout.decode("utf-8")
            )
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise RuntimeError(
                "Could not decode the command execution result."
            ) from error

        if execution_result["timed_out"]:
            raise TimeoutError(execution_result["stderr"])

        return {
            "exit_code": execution_result["exit_code"],
            "stdout": execution_result["stdout"],
            "stderr": execution_result["stderr"],
        }

    def cleanup(self) -> None:
        """Remove the container and temporary workspace."""

        container = self.container
        workspace = self.workspace

        # Clear references even if resource removal raises an exception.
        self.container = None
        self.workspace = None

        removal_error = None

        if container is not None:
            try:
                container.remove(force=True)
            except Exception as error:  # noqa: BLE001
                # Preserve cleanup of the workspace even if Docker removal fails.
                removal_error = error

        if workspace is not None:
            shutil.rmtree(
                workspace.parent,
                ignore_errors=True,
            )

        if removal_error is not None:
            raise removal_error
