
import subprocess

import pytest

from small_software_factory.git_manager import (
    commit_changes,
    create_feature_branch,
    get_change_report,
    initialize_git_repository,
)


@pytest.fixture
def git_repo(tmp_path):
    repo = tmp_path / "repository"
    repo.mkdir()

    (repo / "app.py").write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )

    initialize_git_repository(str(repo))

    return repo


def git_command(repo, *args):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )


def get_reviewed_report(repo):
    """Capture the report that will be approved."""
    report = get_change_report(str(repo))

    assert report["has_changes"] is True

    return report


def test_change_report_does_not_stage_files(git_repo):
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    report = get_change_report(str(git_repo))

    assert report["has_changes"] is True
    assert report["reviewable"] is True
    assert len(report["diff_sha256"]) == 64

    status = subprocess.run(
    ["git", "diff", "--cached", "--quiet"],
    cwd=git_repo,
    check=False,
)

    assert status.returncode == 0


def test_change_report_detects_modified_file(git_repo):
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    report = get_change_report(str(git_repo))

    assert "app.py" in report["changes"]["modified"]


def test_untracked_file_contents_are_included_in_diff(git_repo):
    (git_repo / "new_module.py").write_text(
        "def multiply(a, b):\n    return a * b\n",
        encoding="utf-8",
    )

    report = get_change_report(str(git_repo))

    assert report["has_changes"] is True
    assert report["reviewable"] is True
    assert "new_module.py" in report["diff"]
    assert "def multiply(a, b):" in report["diff"]
    assert "return a * b" in report["diff"]
    assert "new_module.py" in report["changed_paths"]


def test_untracked_binary_file_requires_manual_review(git_repo):
    (git_repo / "image.bin").write_bytes(
        b"\x00\x01\x02\x03\xff"
    )

    report = get_change_report(str(git_repo))

    assert report["has_changes"] is True
    assert report["reviewable"] is False

    assert any(
        "Binary file requires manual review" in reason
        for reason in report["manual_review_reasons"]
    )


def test_oversized_untracked_file_requires_manual_review(git_repo):
    (git_repo / "large.txt").write_text(
        "A" * 100_001,
        encoding="utf-8",
    )

    report = get_change_report(str(git_repo))

    assert report["reviewable"] is False

    assert any(
        "exceeds the review size limit" in reason
        for reason in report["manual_review_reasons"]
    )


def test_commit_changes_with_reviewed_fingerprint(git_repo):
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    create_feature_branch(
        str(git_repo),
        "factory/test-change",
    )

    report = get_reviewed_report(git_repo)

    result = commit_changes(
        str(git_repo),
        "Update add function",
        report["changed_paths"],
        expected_diff_sha256=report["diff_sha256"],
    )

    assert result["branch"] == "factory/test-change"
    assert result["working_tree_clean"] is True
    assert result["reviewed_diff_sha256"] == report["diff_sha256"]

    committed_files = git_command(
        git_repo,
        "show",
        "--pretty=",
        "--name-only",
        "HEAD",
    ).stdout.splitlines()

    assert committed_files == ["app.py"]


def test_commit_rejects_unapproved_changed_file(git_repo):
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    (git_repo / "notes.txt").write_text(
        "Do not commit this yet.",
        encoding="utf-8",
    )

    create_feature_branch(
        str(git_repo),
        "factory/test-change",
    )

    report = get_reviewed_report(git_repo)

    # Capture the baseline commit before attempting the commit.
    baseline_hash = git_command(
        git_repo,
        "rev-parse",
        "HEAD",
    ).stdout.strip()

    # Only app.py is approved, but notes.txt is also changed.
    with pytest.raises(ValueError):
        commit_changes(
            str(git_repo),
            "Update add function",
            ["app.py"],
            expected_diff_sha256=report["diff_sha256"],
        )

    # Neither file should have been committed.
    current_hash = git_command(
        git_repo,
        "rev-parse",
        "HEAD",
    ).stdout.strip()

    assert current_hash == baseline_hash

    assert (git_repo / "notes.txt").exists()


def test_previously_staged_unapproved_file_is_not_committed(git_repo):
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    (git_repo / "notes.txt").write_text(
        "This file must not be committed.",
        encoding="utf-8",
    )

    # Deliberately stage an unapproved file before committing.
    git_command(git_repo, "add", "notes.txt")

    create_feature_branch(
        str(git_repo),
        "factory/staged-safety",
    )

    report = get_reviewed_report(git_repo)

    baseline_hash = git_command(
        git_repo,
        "rev-parse",
        "HEAD",
    ).stdout.strip()

    # The approval only includes app.py, so the commit must be rejected.
    with pytest.raises(ValueError):
        commit_changes(
            str(git_repo),
            "Update add function",
            ["app.py"],
            expected_diff_sha256=report["diff_sha256"],
        )

    current_hash = git_command(
        git_repo,
        "rev-parse",
        "HEAD",
    ).stdout.strip()

    assert current_hash == baseline_hash
    assert (git_repo / "notes.txt").exists()


def test_commit_rejects_unreviewable_changes(git_repo):
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    (git_repo / "image.bin").write_bytes(
        b"\x00\x01\x02"
    )

    create_feature_branch(
        str(git_repo),
        "factory/binary-safety",
    )

    report = get_reviewed_report(git_repo)

    with pytest.raises(ValueError, match="manual review"):
        commit_changes(
            str(git_repo),
            "Update app",
            report["changed_paths"],
            expected_diff_sha256=report["diff_sha256"],
        )


def test_commit_rejects_empty_file_list(git_repo):
    with pytest.raises(ValueError):
        commit_changes(
            str(git_repo),
            "Empty commit",
            [],
        )


def test_commit_rejects_env_file(git_repo):
    (git_repo / ".env").write_text(
        "SECRET=value",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Sensitive file"):
        commit_changes(
            str(git_repo),
            "Attempt secret commit",
            [".env"],
        )


def test_commit_rejects_path_traversal(git_repo):
    with pytest.raises(ValueError, match="outside the repository"):
        commit_changes(
            str(git_repo),
            "Invalid commit",
            ["../outside.txt"],
        )


def test_commit_rejects_unchanged_file(git_repo):
    # Add other.py to the baseline commit.
    (git_repo / "other.py").write_text(
        "print('hello')\n",
        encoding="utf-8",
    )

    git_command(git_repo, "add", "other.py")

    git_command(
        git_repo,
        "commit",
        "-m",
        "Add other.py to baseline",
    )

    # Modify app.py, leaving other.py unchanged.
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    report = get_reviewed_report(git_repo)

    with pytest.raises(ValueError, match="not currently changed"):
        commit_changes(
            str(git_repo),
            "Invalid approval",
            ["other.py"],
            expected_diff_sha256=report["diff_sha256"],
        )


def test_commit_rejects_modified_file_after_review(git_repo):
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 1\n",
        encoding="utf-8",
    )

    report = get_reviewed_report(git_repo)

    # Change the file after its diff was reviewed.
    (git_repo / "app.py").write_text(
        "def add(a, b):\n    return a + b + 999\n",
        encoding="utf-8",
    )

    baseline_hash = git_command(
        git_repo,
        "rev-parse",
        "HEAD",
    ).stdout.strip()

    with pytest.raises(ValueError):
        commit_changes(
            str(git_repo),
            "Update add function",
            report["changed_paths"],
            expected_diff_sha256=report["diff_sha256"],
        )

    current_hash = git_command(
        git_repo,
        "rev-parse",
        "HEAD",
    ).stdout.strip()

    assert current_hash == baseline_hash
