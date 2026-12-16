
from pathlib import Path
from tempfile import TemporaryDirectory

from small_software_factory.sandbox.docker_manager import DockerSandbox
from small_software_factory.sandbox.test_runner import run_python_tests


def test_python_test_runner():

    with TemporaryDirectory(prefix="factory-test-") as temp_dir:

        repository = Path(temp_dir)

        # Create application code.
        app_file = repository / "app.py"

        app_file.write_text(
            "def add(a, b):\n"
            "    return a + b\n",
            encoding="utf-8",
        )

        # Create a pytest test file.
        tests_dir = repository / "tests"
        tests_dir.mkdir()

        test_file = tests_dir / "test_app.py"

        test_file.write_text(
            "from app import add\n\n"
            "def test_add():\n"
            "    assert add(2, 3) == 5\n",
            encoding="utf-8",
        )

        sandbox = DockerSandbox(
            image="software-factory-python:latest",
            timeout=60,
        )

        try:
            sandbox.create_workspace(str(repository))
            sandbox.start_container()

            result = run_python_tests(sandbox)

            print("\nTEST RUNNER RESULT:")
            print(result)

            assert result["status"] == "passed"
            assert result["exit_code"] == 0
            assert "1 passed" in result["stdout"]

            print("\nAutomated test runner passed!")

        finally:
            sandbox.cleanup()


if __name__ == "__main__":
    test_python_test_runner()
