
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from small_software_factory.github_client import GitHubClient

OWNER = "happinesschibuzor"
REPOSITORY = "software-factory-test"

BRANCH_STATE_FILE = (
    Path(tempfile.gettempdir())
    / "small-software-factory-github-push-branch.txt"
)


def run_git(repository_path: Path, *args: str) -> str:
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

    timestamp = datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )
    branch = f"factory/github-push-test-{timestamp}"

    temporary_directory = Path(
        tempfile.mkdtemp(prefix="software-factory-push-")
    )
    repository_path = temporary_directory / REPOSITORY

    # Remove stale branch information from a previous test.
    BRANCH_STATE_FILE.unlink(missing_ok=True)

    try:
        print("\nCloning GitHub repository...")

        client.clone_repository(
            owner=OWNER,
            repository=REPOSITORY,
            destination=str(repository_path),
        )

        print("Repository cloned.")

        print(f"\nCreating unique feature branch: {branch}")

        run_git(
            repository_path,
            "checkout",
            "-b",
            branch,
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
            branch=branch,
        )

        # Save the exact branch for the separate PR integration test.
        BRANCH_STATE_FILE.write_text(
            branch,
            encoding="utf-8",
        )

        print("\nGitHub push successful.")
        print(f"Repository: {result['repository']}")
        print(f"Branch: {result['branch']}")
        print(f"Pushed: {result['pushed']}")

        print(
            "\nRemote branch URL:"
            f"\nhttps://github.com/{OWNER}/{REPOSITORY}/tree/{branch}"
        )

        print("\nBranch information saved for the PR test.")

    except Exception as error:
        print(f"\nIntegration test failed: {error}")
        raise

    finally:
        shutil.rmtree(temporary_directory, ignore_errors=True)
        print("\nTemporary workspace cleaned up.")


if __name__ == "__main__":
    main()
