import tempfile
from pathlib import Path

from small_software_factory.github_client import (
    GitHubAPIError,
    GitHubClient,
)


def main():
    client = GitHubClient()

    with tempfile.TemporaryDirectory(
        prefix="software-factory-clone-"
    ) as temp_dir:

        destination = Path(temp_dir) / "software-factory-test"

        try:
            result = client.clone_repository(
                owner="happinesschibuzor",
                repository="software-factory-test",
                destination=str(destination),
            )

            print("\nRepository cloned successfully.")
            print(f"Repository: {result['repository']}")
            print(f"Destination: {result['destination']}")

            print("\nCloned files:")

            for item in destination.iterdir():
                print(f"- {item.name}")

            print("\nGit remote:")

            import subprocess

            remote = subprocess.run(
                ["git", "remote", "-v"],
                cwd=destination,
                capture_output=True,
                text=True,
                check=True,
            )

            print(remote.stdout)

        except (GitHubAPIError, ValueError) as error:
            print(f"\nClone failed: {error}")


if __name__ == "__main__":
    main()