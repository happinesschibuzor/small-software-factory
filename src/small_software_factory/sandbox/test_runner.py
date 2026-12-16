
from small_software_factory.sandbox.docker_manager import DockerSandbox


def run_python_tests(sandbox: DockerSandbox) -> dict:
    """Run pytest without generating Python or pytest cache files."""

    result = sandbox.execute([
        "python",
        "-B",
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-v",
    ])

    return {
        "status": "passed" if result["exit_code"] == 0 else "failed",
        "exit_code": result["exit_code"],
        "stdout": result["stdout"],
        "stderr": result["stderr"],
    }
