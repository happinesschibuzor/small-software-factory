
from pathlib import Path
from tempfile import TemporaryDirectory

from small_software_factory.agents.software_factory import (
    run_software_factory,
)


def test_software_factory():

    with TemporaryDirectory(prefix="factory-test-") as temp_dir:

        repository = Path(temp_dir)

        # Create a sample application.
        (repository / "app.py").write_text(
            "def add(a, b):\n"
            "    return a + b\n",
            encoding="utf-8",
        )

        # Create its test.
        tests_dir = repository / "tests"
        tests_dir.mkdir()

        (tests_dir / "test_app.py").write_text(
            "from app import add\n\n"
            "def test_add():\n"
            "    assert add(2, 3) == 5\n",
            encoding="utf-8",
        )

        ticket = """
        Add a subtract function to app.py.

        The function should accept two numbers
        and return their difference.
        """

        result = run_software_factory(
            ticket=ticket,
            repository_path=str(repository),
            max_repair_attempts=2,
        )

        print("\nFINAL SOFTWARE FACTORY REPORT:")
        print(result)

        assert result["status"] == "passed"

        # Verify the original repository was not modified.
        original_code = (repository / "app.py").read_text(
            encoding="utf-8"
        )

        assert "subtract" not in original_code

        print("\nSoftware factory integration test passed!")


if __name__ == "__main__":
    test_software_factory()
