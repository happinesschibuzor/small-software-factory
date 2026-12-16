
from pathlib import Path
from tempfile import TemporaryDirectory

from small_software_factory.agents.coding_agent import run_coding_agent


def test_coding_agent():
    with TemporaryDirectory(prefix="coding-agent-test-") as temp_dir:
        repository_path = Path(temp_dir)

        # Create a sample Python file.
        app_file = repository_path / "app.py"
        app_file.write_text(
            "def greet(name):\n"
            "    return f'Hello, {name}'\n",
            encoding="utf-8",
        )

        # Give the coding agent a development ticket.
        ticket = """
        Update the greet function in app.py.

        Requirements:
        1. Add a default value of 'World' to the name parameter.
        2. Ensure calling greet() returns 'Hello, World'.
        3. Preserve the existing function behavior when a name is provided.
        """

        # Run the coding agent.
        result = run_coding_agent(
            ticket=ticket,
            repository_path=str(repository_path),
        )

        print("\nCODING AGENT REPORT:")
        print(result)

        # Inspect the modified file.
        updated_content = app_file.read_text(encoding="utf-8")

        print("\nUPDATED app.py:")
        print(updated_content)

        # Verify the expected modification.
        assert "name='World'" in updated_content or "name = 'World'" in updated_content or 'name="World"' in updated_content, (
            "The coding agent did not add the default name."
        )

        print("\nCoding agent test passed!")


if __name__ == "__main__":
    test_coding_agent()
