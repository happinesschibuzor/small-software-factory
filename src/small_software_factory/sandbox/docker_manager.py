
import json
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
        if cpu_limit <= 0:
            raise ValueError("CPU limit must be greater than zero.")

        if timeout <= 0:
            raise ValueError("Timeout must be greater than zero.")

        self.client = docker.from_env()
        self.image = image
        self.memory_limit = memory_limit
        self.cpu_limit = cpu_limit
        self.timeout = timeout

        self.workspace: Path | None = None
        self.container = None

    def create_workspace(
        self,
        repository_path: str,
        preserve_git: bool = False,
    ) -> Path:
        """
        Create an isolated temporary copy of a repository.

        preserve_git=True copies Git metadata so that the
        original repository history and remotes are retained.

        Credentials and environment files remain excluded.
        """

        if not isinstance(preserve_git, bool):
            raise TypeError("preserve_git must be a boolean.")

        source = Path(repository_path).expanduser().resolve()

        if not source.exists() or not source.is_dir():
            raise ValueError("Repository directory does not exist.")

        temporary_dir = Path(
            tempfile.mkdtemp(prefix="software-factory-")
        )

        self.workspace = temporary_dir / "repository"

        ignored_patterns = list(self.IGNORED_PATTERNS)

        if preserve_git:
            ignored_patterns.remove(".git")

        try:
            shutil.copytree(
                source,
                self.workspace,
                ignore=shutil.ignore_patterns(
                    *ignored_patterns
                ),
            )

            if preserve_git:
                git_metadata = self.workspace / ".git"

                if not git_metadata.exists():
                    raise ValueError(
                        "Git metadata is missing. "
                        "Cannot preserve repository history."
                    )

        except Exception:
            shutil.rmtree(temporary_dir, ignore_errors=True)
            self.workspace = None
            raise

        return self.workspace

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
            user="1000:1000",
            pids_limit=100,
        )

        return self.container.id

    def execute(self, command: list[str]) -> dict:
        """Execute a command with actual timeout enforcement."""

        if self.container is None:
            raise RuntimeError("Container is not running.")

        if not isinstance(command, list) or not command:
            raise ValueError("Command must be a non-empty list.")

        if not all(isinstance(arg, str) for arg in command):
            raise TypeError("Every command argument must be a string.")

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
        except json.JSONDecodeError as error:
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

        if self.container is not None:
            try:
                self.container.remove(force=True)
            finally:
                self.container = None

        if self.workspace is not None:
            temporary_dir = self.workspace.parent

            shutil.rmtree(
                temporary_dir,
                ignore_errors=True,
            )

            self.workspace = None
