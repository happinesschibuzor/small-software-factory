
import tempfile
from pathlib import Path

from small_software_factory.github_client import (
    GitHubAPIError,
    GitHubClient,
)

OWNER = "happinesschibuzor"
REPOSITORY = "software-factory-test"

BASE_BRANCH = "main"

BRANCH_STATE_FILE = (
    Path(tempfile.gettempdir())
    / "small-software-factory-github-push-branch.txt"
)


def main():
    client = GitHubClient()

    if not BRANCH_STATE_FILE.is_file():
        raise RuntimeError(
            "No pushed integration-test branch was found. "
            "Run tests/test_github_push_live.py first."
        )

    head_branch = BRANCH_STATE_FILE.read_text(
        encoding="utf-8"
    ).strip()

    if not head_branch.startswith("factory/github-push-test-"):
        raise RuntimeError(
            "The saved branch name is invalid. "
            "Run the push integration test again."
        )

    print("\nCreating GitHub Pull Request...")
    print(f"Head branch: {head_branch}")
    print(f"Base branch: {BASE_BRANCH}")

    try:
        result = client.create_pull_request(
            owner=OWNER,
            repository=REPOSITORY,
            head=head_branch,
            base=BASE_BRANCH,
            title="test: verify software factory GitHub integration",
            body=(
                "## Summary\n"
                "- Verify GitHub branch pushing.\n"
                "- Add a harmless integration-test file.\n\n"
                "## Testing\n"
                "- Local Git commit created successfully.\n"
                "- Feature branch pushed successfully.\n"
                "- Pull Request creation tested through the GitHub API.\n\n"
                "This is an integration test for the Small Software Factory."
            ),
            draft=False,
            maintainer_can_modify=True,
        )

        print("\nPull Request created successfully.")
        print(f"Repository: {result['repository']}")
        print(f"PR number: {result['number']}")
        print(f"Title: {result['title']}")
        print(f"State: {result['state']}")
        print(f"Head branch: {result['head']}")
        print(f"Base branch: {result['base']}")
        print(f"URL: {result['url']}")

        BRANCH_STATE_FILE.unlink(missing_ok=True)
        print("\nTemporary branch information removed.")

    except GitHubAPIError as error:
        print(f"\nGitHub API error: {error}")
        print(f"Status code: {error.status_code}")
        raise


if __name__ == "__main__":
    main()
