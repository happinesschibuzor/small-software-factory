
import shutil
import subprocess
import tempfile
from pathlib import Path

from small_software_factory.github_client import GitHubClient

OWNER = "happinesschibuzor"
REPOSITORY = "software-factory-test"
BRANCH = "factory/github-push-integration-test"


def run_git(repository_path: Path, *args: str):
    result = subprocess.run(
        ["git", *args],
        cwd=repository_path,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def main():
    client = GitHubClient()

    temporary_directory = Path(
        tempfile.mkdtemp(prefix="software-factory-push-")
    )

    repository_path = temporary_directory / REPOSITORY

    try:
        print("\nCloning GitHub repository...")

        client.clone_repository(
            owner=OWNER,
            repository=REPOSITORY,
            destination=str(repository_path),
        )

        print("Repository cloned.")

        print("\nCreating integration-test branch...")

        run_git(
            repository_path,
            "checkout",
            "-b",
            BRANCH,
        )

        test_file = repository_path / "github_push_test.txt"

        test_file.write_text(
            "GitHub push integration test successful.\n",
            encoding="utf-8",
        )

        run_git(repository_path, "add", "github_push_test.txt")

        run_git(
            repository_path,
            "commit",
            "-m",
            "test: verify GitHub branch push",
        )

        print("Test commit created.")

        print("\nPushing branch to GitHub...")

        result = client.push_branch(
            repository_path=str(repository_path),
            owner=OWNER,
            repository=REPOSITORY,
            branch=BRANCH,
        )

        print("\nGitHub push successful.")
        print(f"Repository: {result['repository']}")
        print(f"Branch: {result['branch']}")
        print(f"Pushed: {result['pushed']}")

        print(
            "\nRemote branch URL:"
            f"\nhttps://github.com/{OWNER}/{REPOSITORY}/tree/{BRANCH}"
        )

    except Exception as error:
        print(f"\nIntegration test failed: {error}")
        raise

    finally:
        shutil.rmtree(temporary_directory, ignore_errors=True)
        print("\nTemporary workspace cleaned up.")


if __name__ == "__main__":
    main()
