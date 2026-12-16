
from small_software_factory.agents.repository_agent import (
    inspect_repository,
)


def main():

    ticket = """
    Title: Improve repository configuration.

    Description:
    Inspect the existing project configuration and
    identify how dependencies and test execution are managed.

    Requirements:
    - Identify the dependency management configuration.
    - Identify the testing configuration.
    - Recommend improvements if necessary.

    Do not modify any files.
    """

    result = inspect_repository(
        ticket=ticket,
        repository_path=".",
    )

    print("\nREPOSITORY INSPECTION RESULT")
    print("=" * 60)
    print(result)


if __name__ == "__main__":
    main()
