
from small_software_factory.github_client import (
    GitHubAPIError,
    GitHubClient,
)


def main():
    client = GitHubClient()

    try:
        user = client.get_authenticated_user()

        print("\nGitHub authentication successful.")
        print(f"Username: {user.get('login')}")

        repository = client.check_repository_access(
            owner="happinesschibuzor",
            repository="software-factory-test",
        )

        print("\nRepository access verified.")
        print(f"Repository: {repository['repository']}")
        print(f"Private: {repository['private']}")
        print(f"Push permission: {repository['permissions']['push']}")
        print(f"Pull permission: {repository['permissions']['pull']}")

    except GitHubAPIError as error:
        print(f"\nGitHub API error: {error}")
        print(f"Status code: {error.status_code}")

    except ValueError as error:
        print(f"\nConfiguration error: {error}")


if __name__ == "__main__":
    main()
