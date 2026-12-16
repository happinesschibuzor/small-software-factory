
from small_software_factory.github_client import (
    GitHubAPIError,
    GitHubClient,
)

OWNER = "happinesschibuzor"
REPOSITORY = "software-factory-test"

HEAD_BRANCH = "factory/github-push-integration-test"
BASE_BRANCH = "main"


def main():
    client = GitHubClient()

    print("\nCreating GitHub Pull Request...")

    try:
        result = client.create_pull_request(
            owner=OWNER,
            repository=REPOSITORY,
            head=HEAD_BRANCH,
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

    except GitHubAPIError as error:
        print(f"\nGitHub API error: {error}")
        print(f"Status code: {error.status_code}")
        raise


if __name__ == "__main__":
    main()
