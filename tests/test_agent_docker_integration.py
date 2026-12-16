
from pathlib import Path
from tempfile import TemporaryDirectory

from small_software_factory.agents.coding_agent import run_coding_agent
from small_software_factory.sandbox.docker_manager import DockerSandbox


def test_agent_with_docker():

    with TemporaryDirectory(prefix="factory-original-") as temp_dir:

        original_repository = Path(temp_dir)

        # Create the original application.
        app_file = original_repository / "app.py"

        original_content = (
            "def greet(name):\n"
            "    return f'Hello, {name}'\n"
        )

        app_file.write_text(
            original_content,
            encoding="utf-8",
        )

        sandbox = DockerSandbox(timeout=30)

        try:
            # 1. Create the isolated workspace first.
            workspace = sandbox.create_workspace(
                str(original_repository)
            )

            print(f"\nSandbox workspace: {workspace}")

            # 2. Give the coding agent the workspace path.
            ticket = """
            Update the greet function in app.py.

            Requirements:
            1. Give name a default value of 'World'.
            2. greet() must return 'Hello, World'.
            3. greet('Alice') must return 'Hello, Alice'.
            """

            result = run_coding_agent(
                ticket=ticket,
                repository_path=str(workspace),
            )

            print("\nCODING AGENT REPORT:")
            print(result)

            # 3. Confirm that the agent modified the workspace.
            updated_file = workspace / "app.py"

            assert updated_file.exists()

            updated_content = updated_file.read_text(
                encoding="utf-8"
            )

            print("\nUPDATED FILE:")
            print(updated_content)

            assert updated_content != original_content

            # 4. Start Docker with the same workspace mounted.
            sandbox.start_container()

            # 5. Execute tests against the agent's modifications.
            execution = sandbox.execute([
                "python",
                "-c",
                (
                    "from app import greet; "
                    "assert greet() == 'Hello, World'; "
                    "assert greet('Alice') == 'Hello, Alice'; "
                    "print('All application tests passed!')"
                ),
            ])

            print("\nDOCKER EXECUTION:")
            print(execution)

            assert execution["exit_code"] == 0, execution["stderr"]

            assert (
                "All application tests passed!"
                in execution["stdout"]
            )

            # 6. Confirm the original repository was untouched.
            original_after = app_file.read_text(
                encoding="utf-8"
            )

            assert original_after == original_content

            print("\nOriginal repository remains unchanged.")
            print("Agent + Docker integration test passed!")

        finally:
            sandbox.cleanup()


if __name__ == "__main__":
    test_agent_with_docker()
