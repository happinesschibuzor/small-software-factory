
import subprocess

import pytest

from small_software_factory.git_manager import (
    commit_changes,
    create_feature_branch,
    generate_branch_name,
    get_change_report,
    initialize_git_repository,
)


@pytest.fixture
def git_repository(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    (repository / "app.py").write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )

    initialize_git_repository(str(repository))

    return repository


def get_reviewed_fingerprint(repository):
    """Capture the diff fingerprint before the commit."""
    report = get_change_report(str(repository))

    assert report["has_changes"] is True
    assert report["reviewable"] is True

    return report["diff_sha256"]


def test_generate_branch_name():
    first_branch = generate_branch_name(
        "Add a subtract function to app.py"
    )
    second_branch = generate_branch_name(
        "Add a subtract function to app.py"
    )

    expected_prefix = (
        "factory/add-a-subtract-function-to-app-py-"
    )

    assert first_branch.startswith(expected_prefix)
    assert second_branch.startswith(expected_prefix)
    assert first_branch != second_branch


def test_generate_branch_name_rejects_empty_ticket():
    with pytest.raises(ValueError):
        generate_branch_name("")


def test_create_feature_branch(git_repository):
    branch = create_feature_branch(
        str(git_repository),
        "factory/add-subtract",
    )

    result = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=git_repository,
        capture_output=True,
        text=True,
        check=True,
    )

    assert branch == "factory/add-subtract"
    assert result.stdout.strip() == branch


def test_commit_changes(git_repository):
    create_feature_branch(
        str(git_repository),
        "factory/add-subtract",
    )

    (git_repository / "app.py").write_text(
        "def add(a, b):\n"
        "    return a + b\n\n"
        "def subtract(a, b):\n"
        "    return a - b\n",
        encoding="utf-8",
    )

    fingerprint = get_reviewed_fingerprint(git_repository)

    result = commit_changes(
        str(git_repository),
        "feat: add subtract function",
        ["app.py"],
        expected_diff_sha256=fingerprint,
    )

    assert result["commit_hash"]
    assert result["branch"] == "factory/add-subtract"
    assert result["working_tree_clean"] is True
    assert result["reviewed_diff_sha256"] == fingerprint


def test_commit_changes_rejects_empty_message(git_repository):
    with pytest.raises(ValueError, match="Commit message"):
        commit_changes(
            str(git_repository),
            "",
            ["app.py"],
        )


def test_commit_changes_rejects_no_changes(git_repository):
    with pytest.raises(
        ValueError,
        match="No approved changes",
    ):
        commit_changes(
            str(git_repository),
            "feat: add feature",
            ["app.py"],
        )


def test_create_feature_branch_rejects_existing_branch(git_repository):
    create_feature_branch(
        str(git_repository),
        "factory/add-subtract",
    )

    with pytest.raises(ValueError, match="already exists"):
        create_feature_branch(
            str(git_repository),
            "factory/add-subtract",
        )


def test_commit_rejects_missing_fingerprint(git_repository):
    (git_repository / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        commit_changes(
            str(git_repository),
            "Update add function",
            ["app.py"],
        )


@pytest.mark.parametrize(
    "fingerprint",
    [
        "",
        "invalid",
        "a" * 63,
        "a" * 65,
    ],
)
def test_commit_rejects_invalid_fingerprint(
    git_repository,
    fingerprint,
):
    (git_repository / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        commit_changes(
            str(git_repository),
            "Update add function",
            ["app.py"],
            expected_diff_sha256=fingerprint,
        )


def test_commit_rejects_changes_after_review(git_repository):
    (git_repository / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    fingerprint = get_reviewed_fingerprint(git_repository)

    # Modify the file after the review fingerprint was captured.
    (git_repository / "app.py").write_text(
        "def add(a, b):\n    return a + b + 100\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        commit_changes(
            str(git_repository),
            "Update add function",
            ["app.py"],
            expected_diff_sha256=fingerprint,
        )

    # No commit should have been created.
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=git_repository,
        capture_output=True,
        text=True,
        check=True,
    )

    baseline = subprocess.run(
        ["git", "rev-list", "--max-count=1", "HEAD"],
        cwd=git_repository,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == baseline.stdout.strip()
