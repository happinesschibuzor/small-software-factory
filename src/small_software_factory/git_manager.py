
import difflib
import hashlib
import re
import subprocess
from pathlib import Path

SENSITIVE_FILES = {
    ".env",
    "credentials.json",
    "secrets.json",
    "id_rsa",
    "id_ed25519",
}

SENSITIVE_EXTENSIONS = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}

MAX_UNTRACKED_FILE_SIZE = 100_000


def run_git(repository_path: str, *args: str) -> str:
    """Execute a Git command inside the specified repository."""

    result = subprocess.run(
        ["git", *args],
        cwd=repository_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Git command failed: git {' '.join(args)}\n"
            f"{result.stderr.strip()}"
        )

    return result.stdout.rstrip("\r\n")


def calculate_diff_fingerprint(diff: str) -> str:
    """Return a SHA-256 fingerprint for a Git diff."""

    if not isinstance(diff, str):
     raise TypeError("Git diff must be a string.")

    return hashlib.sha256(diff.encode("utf-8")).hexdigest()


def validate_repository(repository_path: str) -> Path:
    """Validate and resolve a Git repository path."""

    root = Path(repository_path).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Invalid repository directory.")

    if not (root / ".git").exists():
        raise ValueError("Workspace is not a Git repository.")

    return root


def validate_file_path(root: Path, file_path: str) -> Path:
    """
    Validate a repository-relative path.

    Reject traversal, symlinks, sensitive files, and Git metadata.
    """

    if not isinstance(file_path, str) or not file_path.strip():
        raise ValueError("File path cannot be empty.")

    relative = Path(file_path)

    if relative.is_absolute():
        raise ValueError("Access outside the repository is not allowed.")

    if ".." in relative.parts:
        raise ValueError("Access outside the repository is not allowed.")

    current = root

    for part in relative.parts:
        current = current / part

        if current.is_symlink():
            raise ValueError("Symbolic links cannot be committed.")

    target = current.resolve()

    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError("Access outside the repository is not allowed.")

    if target == root:
        raise ValueError("A file path is required.")

    parts = [part.lower() for part in relative.parts]

    if ".git" in parts:
        raise ValueError("Git metadata cannot be committed.")

    name = relative.name.lower()

    if (
        name in SENSITIVE_FILES
        or name.startswith(".env.")
        or Path(name).suffix.lower() in SENSITIVE_EXTENSIONS
    ):
        raise ValueError(
            f"Sensitive file cannot be committed: {file_path}"
        )

    return target


def initialize_git_repository(repository_path: str) -> str:
    """Initialize Git and create a baseline commit."""

    root = Path(repository_path).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Invalid repository directory.")

    if (root / ".git").exists():
        raise ValueError("Workspace is already a Git repository.")

    run_git(str(root), "init")

    run_git(str(root), "config", "user.name", "Software Factory")
    run_git(
        str(root),
        "config",
        "user.email",
        "software-factory@localhost",
    )

    exclude_file = root / ".git" / "info" / "exclude"

    exclude_patterns = [
        "",
        "# Software Factory generated files",
        "__pycache__/",
        "*.py[cod]",
        ".pytest_cache/",
        ".ruff_cache/",
        ".mypy_cache/",
        ".coverage",
        "htmlcov/",
        ".env",
        ".env.*",
        "*.pem",
        "*.key",
        "*.p12",
        "*.pfx",
    ]

    with exclude_file.open("a", encoding="utf-8") as file:
        file.write("\n".join(exclude_patterns) + "\n")

    run_git(str(root), "add", "-A")

    run_git(
        str(root),
        "commit",
        "--allow-empty",
        "-m",
        "Initial workspace snapshot",
    )

    return "Git repository initialized with baseline commit."


def _parse_status(status_output: str) -> dict:
    """Parse NUL-delimited Git porcelain status output."""

    changes = {
        "added": [],
        "modified": [],
        "deleted": [],
        "renamed": [],
    }

    for entry in status_output.split("\0"):
        if not entry:
            continue

        if len(entry) < 4:
            continue

        status = entry[:2]
        file_path = entry[3:]

        if status == "??" or "A" in status:
            changes["added"].append(file_path)

        elif "D" in status:
            changes["deleted"].append(file_path)

        elif "R" in status:
            changes["renamed"].append(file_path)

        else:
            changes["modified"].append(file_path)

    return changes


def _build_untracked_diff(
    root: Path,
    file_paths: list[str],
) -> tuple[list[str], list[str]]:
    """
    Build unified diffs for added text files.

    This function is also used for staged added files so their
    diff representation remains consistent before and after staging.

    Binary, oversized, invalid, and unsafe files require manual review.
    """

    diffs = []
    manual_review_reasons = []

    for file_path in file_paths:
        try:
            target = validate_file_path(root, file_path)

            if not target.is_file():
                manual_review_reasons.append(
                    f"Untracked path is not a regular file: {file_path}"
                )
                continue

            if target.stat().st_size > MAX_UNTRACKED_FILE_SIZE:
                manual_review_reasons.append(
                    f"Untracked file exceeds the review size limit: "
                    f"{file_path}"
                )
                continue

            raw_content = target.read_bytes()

            if b"\x00" in raw_content:
                manual_review_reasons.append(
                    f"Binary file requires manual review: {file_path}"
                )
                continue

            try:
                content = raw_content.decode("utf-8")
            except UnicodeDecodeError:
                manual_review_reasons.append(
                    f"Binary or non-UTF-8 file requires manual review: "
                    f"{file_path}"
                )
                continue

            lines = content.splitlines(keepends=True)

            if content and not content.endswith(("\n", "\r")):
                lines[-1] += "\n"

            diff_lines = difflib.unified_diff(
                [],
                lines,
                fromfile="/dev/null",
                tofile=file_path,
            )

            diffs.append("".join(diff_lines))

        except (OSError, ValueError) as error:
            manual_review_reasons.append(
                f"Cannot safely review {file_path}: {error}"
            )

    return diffs, manual_review_reasons


def get_change_report(repository_path: str) -> dict:
    """
    Collect workspace changes without staging them.

    Added files are represented using the same custom unified-diff
    format whether staged or untracked.

    This prevents Git's staged diff formatting from changing the
    reviewed fingerprint for newly added files.

    Unsupported changes require manual review.
    """

    root = validate_repository(repository_path)

    status_output = run_git(
        str(root),
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--no-renames",
    )

    changes = _parse_status(status_output)

    added_paths = changes["added"]

    # Exclude added files from Git's tracked diff.
    # They are represented separately using our custom diff builder.
    diff_args = [
        "diff",
        "HEAD",
        "--no-ext-diff",
        "--no-renames",
        "--",
        ".",
    ]

    for file_path in added_paths:
        diff_args.append(
            f":(exclude,literal){file_path}"
        )

    tracked_diff = run_git(
        str(root),
        *diff_args,
    )

    # Build a consistent diff for all added files.
    # This works for both staged and unstaged added files.
    added_diffs, manual_review_reasons = _build_untracked_diff(
        root,
        added_paths,
    )

    diff_parts = []

    if tracked_diff:
        diff_parts.append(tracked_diff)

        if (
            "Binary files " in tracked_diff
            or "GIT binary patch" in tracked_diff
        ):
            manual_review_reasons.append(
                "Tracked binary changes require manual review."
            )

    diff_parts.extend(added_diffs)

    diff_output = "\n".join(diff_parts)

    total_changes = sum(
        len(files)
        for files in changes.values()
    )

    changed_paths = [
        file_path
        for files in changes.values()
        for file_path in files
    ]

    return {
        "total_changes": total_changes,
        "changes": changes,
        "changed_paths": changed_paths,
        "diff": diff_output,
        "diff_sha256": calculate_diff_fingerprint(diff_output),
        "has_changes": total_changes > 0,
        "reviewable": not manual_review_reasons,
        "manual_review_reasons": manual_review_reasons,
    }


def generate_branch_name(ticket: str) -> str:
    """Generate a safe Git branch name from a ticket."""

    if not isinstance(ticket, str) or not ticket.strip():
        raise ValueError("Ticket cannot be empty.")

    slug = ticket.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")[:50].strip("-")

    if not slug:
        raise ValueError("Could not generate a valid branch name.")

    return f"factory/{slug}"


def create_feature_branch(
    repository_path: str,
    branch_name: str,
) -> str:
    """Create and switch to a new feature branch."""

    root = validate_repository(repository_path)

    if not isinstance(branch_name, str) or not branch_name.strip():
        raise ValueError("Branch name cannot be empty.")

    run_git(
        str(root),
        "check-ref-format",
        "--branch",
        branch_name,
    )

    existing = run_git(
        str(root),
        "branch",
        "--list",
        branch_name,
    )

    if existing:
        raise ValueError(f"Branch already exists: {branch_name}")

    run_git(str(root), "switch", "-c", branch_name)

    return branch_name


def commit_changes(
    repository_path: str,
    commit_message: str,
    file_paths: list[str],
    expected_diff_sha256: str | None = None,
) -> dict:
    """
    Commit explicitly approved paths only if the current diff matches
    the exact diff reviewed by the change reviewer.

    The expected fingerprint is mandatory. The diff is checked before
    staging and again after staging, immediately before committing.
    """

    root = validate_repository(repository_path)

    # 1. Validate commit message.
    if not isinstance(commit_message, str) or not commit_message.strip():
        raise ValueError("Commit message cannot be empty.")

    # 2. Validate approved file list.
    if not isinstance(file_paths, list) or not file_paths:
        raise ValueError("At least one approved file path is required.")

    # 3. Validate every approved path before checking the fingerprint.
    approved_paths = []

    for file_path in file_paths:
        target = validate_file_path(root, file_path)
        relative_path = target.relative_to(root).as_posix()

        if relative_path not in approved_paths:
            approved_paths.append(relative_path)

    # 4. Generate the current change report.
    current_report = get_change_report(str(root))

    # 5. Reject repositories with no changes.
    if not current_report["has_changes"]:
        raise ValueError("No approved changes are available to commit.")

    # 6. Reject changes that cannot be reviewed automatically.
    if not current_report["reviewable"]:
        raise ValueError(
            "Changes require manual review and cannot be committed automatically."
        )

    # 7. Verify that every approved file is actually changed.
    changed_paths = set(current_report["changed_paths"])

    for approved_path in approved_paths:
        if approved_path not in changed_paths:
            raise ValueError(
                f"Approved file is not currently changed: {approved_path}"
            )

    # 8. Require approval for every changed file.
    if set(approved_paths) != changed_paths:
        raise ValueError(
            "Approved file paths do not exactly match the current changed files."
        )

    # 9. Validate the reviewed diff fingerprint.
    if (
        not isinstance(expected_diff_sha256, str)
        or not re.fullmatch(r"[a-fA-F0-9]{64}", expected_diff_sha256)
    ):
        raise ValueError(
            "A valid SHA-256 fingerprint from the approved review is required."
        )

    expected_diff_sha256 = expected_diff_sha256.lower()

    # 10. Verify the current diff matches the approved review.
    if current_report["diff_sha256"] != expected_diff_sha256:
        raise ValueError(
            "The Git diff has changed since review. "
            "Commit blocked; the changes must be reviewed again."
        )

    # 11. Clear pre-existing staged changes.
    run_git(str(root), "reset", "--quiet")

    # 12. Stage only explicitly approved paths.
    run_git(
        str(root),
        "--literal-pathspecs",
        "add",
        "-A",
        "--",
        *approved_paths,
    )

    staged_diff = run_git(
        str(root),
        "diff",
        "--cached",
        "--no-ext-diff",
        "--no-renames",
    )

    if not staged_diff:
        run_git(str(root), "reset", "--quiet")
        raise ValueError("No approved changes were staged.")

    # 13. Verify the complete workspace still matches the reviewed diff.
    staged_report = get_change_report(str(root))

    if (
        not staged_report["has_changes"]
        or not staged_report["reviewable"]
        or staged_report["diff_sha256"] != expected_diff_sha256
    ):
        run_git(str(root), "reset", "--quiet")

        raise ValueError(
            "The changes no longer match the reviewed diff after staging. "
            "Commit blocked; the changes must be reviewed again."
        )

    # 14. Verify staged paths match approved paths.
    if set(staged_report["changed_paths"]) != set(approved_paths):
        run_git(str(root), "reset", "--quiet")

        raise ValueError(
            "Staged paths do not match the approved file paths. "
            "Commit blocked."
        )

    # 15. Commit approved changes.
    run_git(
        str(root),
        "commit",
        "-m",
        commit_message.strip(),
    )

    commit_hash = run_git(str(root), "rev-parse", "HEAD")

    current_branch = run_git(
        str(root),
        "branch",
        "--show-current",
    )

    working_tree = run_git(
        str(root),
        "status",
        "--porcelain",
    )

    return {
        "commit_hash": commit_hash,
        "branch": current_branch,
        "message": commit_message.strip(),
        "reviewed_diff_sha256": expected_diff_sha256,
        "working_tree_clean": not bool(working_tree),
    }
