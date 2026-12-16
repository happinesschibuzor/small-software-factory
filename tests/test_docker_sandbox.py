
import os
from types import SimpleNamespace

import docker
import pytest

from small_software_factory.sandbox.docker_manager import DockerSandbox


class FakeImages:
    def get(self, image):
        return image


class FakeContainers:
    def __init__(self):
        self.run_arguments = None

    def run(self, **kwargs):
        self.run_arguments = kwargs
        return SimpleNamespace(id="fake-container-id")


class FakeDockerClient:
    def __init__(self):
        self.images = FakeImages()
        self.containers = FakeContainers()


def create_sandbox(monkeypatch):
    client = FakeDockerClient()

    monkeypatch.setattr(
        docker,
        "from_env",
        lambda: client,
    )

    sandbox = DockerSandbox()

    return sandbox, client


def test_rejects_invalid_cpu_limit(monkeypatch):
    monkeypatch.setattr(
        docker,
        "from_env",
        lambda: FakeDockerClient(),
    )

    with pytest.raises(ValueError):
        DockerSandbox(cpu_limit=0)

    with pytest.raises(ValueError):
        DockerSandbox(cpu_limit=-1)

    with pytest.raises(ValueError):
        DockerSandbox(cpu_limit=float("inf"))

    with pytest.raises(ValueError):
        DockerSandbox(cpu_limit=float("nan"))


def test_rejects_invalid_timeout(monkeypatch):
    monkeypatch.setattr(
        docker,
        "from_env",
        lambda: FakeDockerClient(),
    )

    with pytest.raises(ValueError):
        DockerSandbox(timeout=0)

    with pytest.raises(ValueError):
        DockerSandbox(timeout=-1)

    with pytest.raises(ValueError):
        DockerSandbox(timeout=1.5)


def test_rejects_empty_memory_limit(monkeypatch):
    monkeypatch.setattr(
        docker,
        "from_env",
        lambda: FakeDockerClient(),
    )

    with pytest.raises(ValueError):
        DockerSandbox(memory_limit="")

    with pytest.raises(ValueError):
        DockerSandbox(memory_limit="   ")


def test_create_workspace_copies_repository(
    tmp_path,
    monkeypatch,
):
    sandbox, _ = create_sandbox(monkeypatch)

    repository = tmp_path / "repository"
    repository.mkdir()

    source_file = repository / "app.py"
    source_file.write_text(
        "print('hello')",
        encoding="utf-8",
    )

    workspace = sandbox.create_workspace(str(repository))

    assert workspace.exists()
    assert (workspace / "app.py").read_text(
        encoding="utf-8"
    ) == "print('hello')"

    sandbox.cleanup()


def test_workspace_excludes_environment_files(
    tmp_path,
    monkeypatch,
):
    sandbox, _ = create_sandbox(monkeypatch)

    repository = tmp_path / "repository"
    repository.mkdir()

    (repository / "app.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    (repository / ".env").write_text(
        "SECRET=value",
        encoding="utf-8",
    )

    (repository / ".env.production").write_text(
        "SECRET=value",
        encoding="utf-8",
    )

    workspace = sandbox.create_workspace(str(repository))

    assert (workspace / "app.py").exists()
    assert not (workspace / ".env").exists()
    assert not (workspace / ".env.production").exists()

    sandbox.cleanup()


def test_workspace_rejects_symbolic_links(
    tmp_path,
    monkeypatch,
):
    sandbox, _ = create_sandbox(monkeypatch)

    repository = tmp_path / "repository"
    repository.mkdir()

    external_file = tmp_path / "outside.txt"
    external_file.write_text(
        "external content",
        encoding="utf-8",
    )

    link = repository / "external-link"

    try:
        os.symlink(external_file, link)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic links are not supported in this environment.")

    with pytest.raises(ValueError, match="Symbolic links"):
        sandbox.create_workspace(str(repository))

    assert sandbox.workspace is None


@pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX permission bits are not equivalent on Windows.",
)
def test_workspace_uses_restricted_permissions(
    tmp_path,
    monkeypatch,
):
    sandbox, _ = create_sandbox(monkeypatch)

    repository = tmp_path / "repository"
    repository.mkdir()

    (repository / "app.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    workspace = sandbox.create_workspace(str(repository))

    directory_mode = workspace.stat().st_mode & 0o777
    file_mode = (workspace / "app.py").stat().st_mode & 0o777

    assert directory_mode == 0o700
    assert file_mode == 0o600

    sandbox.cleanup()


def test_container_starts_with_security_restrictions(
    tmp_path,
    monkeypatch,
):
    sandbox, client = create_sandbox(monkeypatch)

    sandbox.workspace = tmp_path

    container_id = sandbox.start_container()

    arguments = client.containers.run_arguments

    assert container_id == "fake-container-id"
    assert arguments["network_disabled"] is True
    assert arguments["read_only"] is True
    assert arguments["cap_drop"] == ["ALL"]
    assert arguments["security_opt"] == [
        "no-new-privileges:true"
    ]
    assert arguments["pids_limit"] == 100
    assert arguments["mem_limit"] == "512m"
    assert arguments["nano_cpus"] == 1_000_000_000
    assert arguments["user"] == DockerSandbox._container_user()
    assert "/tmp" in arguments["tmpfs"]
    assert "size=64m" in arguments["tmpfs"]["/tmp"]

    assert arguments["volumes"] == {
        str(tmp_path): {
            "bind": "/workspace",
            "mode": "rw",
        }
    }

    sandbox.container = None
    sandbox.workspace = None


def test_start_container_requires_workspace(monkeypatch):
    sandbox, _ = create_sandbox(monkeypatch)

    with pytest.raises(
        RuntimeError,
        match="Create a workspace first",
    ):
        sandbox.start_container()


def test_create_workspace_rejects_second_workspace(
    tmp_path,
    monkeypatch,
):
    sandbox, _ = create_sandbox(monkeypatch)

    repository = tmp_path / "repository"
    repository.mkdir()

    sandbox.create_workspace(str(repository))

    with pytest.raises(
        RuntimeError,
        match="already been created",
    ):
        sandbox.create_workspace(str(repository))

    sandbox.cleanup()


def test_execute_rejects_invalid_command(monkeypatch):
    sandbox, _ = create_sandbox(monkeypatch)

    sandbox.container = object()

    with pytest.raises(ValueError):
        sandbox.execute([])

    with pytest.raises(TypeError):
        sandbox.execute(["python", None])

    with pytest.raises(TypeError):
        sandbox.execute(["python", "bad\x00argument"])


def test_cleanup_removes_workspace_even_if_container_removal_fails(
    tmp_path,
    monkeypatch,
):
    sandbox, _ = create_sandbox(monkeypatch)

    temporary_directory = tmp_path / "temporary"
    workspace = temporary_directory / "repository"
    workspace.mkdir(parents=True)

    (workspace / "app.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    class FailingContainer:
        def remove(self, force=False):
            raise RuntimeError("Container removal failed.")

    sandbox.workspace = workspace
    sandbox.container = FailingContainer()

    with pytest.raises(
        RuntimeError,
        match="Container removal failed",
    ):
        sandbox.cleanup()

    assert not temporary_directory.exists()
    assert sandbox.workspace is None
    assert sandbox.container is None


def test_cleanup_removes_workspace_normally(
    tmp_path,
    monkeypatch,
):
    sandbox, _ = create_sandbox(monkeypatch)

    temporary_directory = tmp_path / "temporary"
    workspace = temporary_directory / "repository"
    workspace.mkdir(parents=True)

    class FakeContainer:
        def __init__(self):
            self.removed = False

        def remove(self, force=False):
            self.removed = True

    container = FakeContainer()

    sandbox.workspace = workspace
    sandbox.container = container

    sandbox.cleanup()

    assert container.removed is True
    assert not temporary_directory.exists()
    assert sandbox.workspace is None
    assert sandbox.container is None


@pytest.mark.skipif(
    os.getenv("RUN_DOCKER_INTEGRATION") != "1",
    reason="Set RUN_DOCKER_INTEGRATION=1 to run the live Docker test.",
)
def test_docker_timeout(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    sandbox = DockerSandbox(timeout=2)

    try:
        sandbox.create_workspace(str(repository))
        sandbox.start_container()

        with pytest.raises(TimeoutError):
            sandbox.execute([
                "python",
                "-c",
                "import time; time.sleep(15)",
            ])

    finally:
        sandbox.cleanup()
