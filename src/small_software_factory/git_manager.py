
import difflib
import hashlib
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

SENSITIVE_FILES = {
    ".env",
    ".npmrc",
    ".pypirc",
    ".netrc",
    "credentials",
    "credentials.json",
    "secrets.json",
    "id_rsa",
    "id_ed25519",
    "service-account.json",
    "terraform.tfstate",
}

SENSITIVE_EXTENSIONS = {
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".keystore",
    ".tfstate",
}

PROTECTED_BRANCHES = {
    "main",
    "master",
    "develop",
}

PROTECTED_BRANCH_PREFIXES = (
    "release/",
)

MAX_UNTRACKED_FILE_SIZE = 100_000
GIT_COMMAND_TIMEOUT = 30


def run_git(
    repository_path: str,
    *args: str,
    timeout: int = GIT_COMMAND_TIMEOUT,
) -> str:
    """Execute a bounded Git command inside the specified repository."""

    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
        raise ValueError("Git command timeout must be a positive integer.")

    try:
        result = subprocess.run(
            ["git", *args],
            cwd=repository_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            f"Git command timed out after {timeout} seconds."
        ) from error
    except OSError as error:
        raise RuntimeError(
            f"Could not execute Git command: {error}"
        ) from error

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


def _is_sensitive_path(relative: Path) -> bool:
    """Determine whether a repository-relative path may contain secrets."""

    parts = [part.lower() for part in relative.parts]
    name = relative.name.lower()

    if name in SENSITIVE_FILES:
        return True

    if name.startswith(".env"):
        return True

    if Path(name).suffix.lower() in SENSITIVE_EXTENSIONS:
        return True

    if ".aws" in parts and name == "credentials":
        return True

    return ".ssh" in parts and name in {
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
    }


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
    except ValueError as error:
        raise ValueError(
            "Access outside the repository is not allowed."
        ) from error

    if target == root:
        raise ValueError("A file path is required.")

    parts = [part.lower() for part in relative.parts]

    if ".git" in parts:
        raise ValueError("Git metadata cannot be committed.")

    if _is_sensitive_path(relative):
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
        "*.jks",
        "*.keystore",
        ".npmrc",
        ".pypirc",
        ".netrc",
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

    Added files use a consistent custom unified-diff format.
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

    diff_args = [
        "diff",
        "HEAD",
        "--no-ext-diff",
        "--no-textconv",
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
    """Generate a unique, safe Git branch name from a ticket."""

    if not isinstance(ticket, str) or not ticket.strip():
        raise ValueError("Ticket cannot be empty.")

    slug = ticket.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")[:50].strip("-")

    if not slug:
        raise ValueError("Could not generate a valid branch name.")

    unique_id = uuid.uuid4().hex[:8]

    return f"factory/{slug}-{unique_id}"


def is_protected_branch(branch_name: str) -> bool:
    """Return whether automated commits or pushes are blocked on a branch."""

    if not isinstance(branch_name, str):
        return False

    return (
        branch_name in PROTECTED_BRANCHES
        or any(
            branch_name.startswith(prefix)
            for prefix in PROTECTED_BRANCH_PREFIXES
        )
    )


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


def _ensure_no_preexisting_staged_changes(root: Path) -> None:
    """
    Reject commits when the Git index already contains staged changes.

    This prevents the factory from discarding or accidentally including
    changes staged by another process or by the user.
    """

    staged_paths = run_git(
        str(root),
        "diff",
        "--cached",
        "--name-only",
        "-z",
    )

    if staged_paths:
        raise ValueError(
            "The Git index already contains staged changes. "
            "Commit blocked to preserve existing staged work. "
            "Review or commit those changes separately before retrying."
        )


def _ensure_branch_is_not_protected(root: Path) -> str:
    """Get the current branch and reject protected branches."""

    current_branch = run_git(
        str(root),
        "branch",
        "--show-current",
    )

    if not current_branch:
        raise ValueError(
            "Cannot automatically commit from a detached HEAD."
        )

    if is_protected_branch(current_branch):
        raise ValueError(
            f"Automated commits are blocked on protected branch: "
            f"{current_branch}"
        )

    return current_branch


def commit_changes(
    repository_path: str,
    commit_message: str,
    file_paths: list[str],
    expected_diff_sha256: str | None = None,
) -> dict:
    """
    Commit explicitly approved paths only if the current diff matches
    the exact diff reviewed by the change reviewer.

    The expected fingerprint is mandatory.

    Pre-existing staged changes are rejected without being modified.
    Git hooks are disabled for the automated commit.
    Protected branches cannot receive automated commits.
    """

    root = validate_repository(repository_path)

    # 1. Validate the commit message.
    if not isinstance(commit_message, str) or not commit_message.strip():
        raise ValueError("Commit message cannot be empty.")

    # 2. Validate the approved file list.
    if not isinstance(file_paths, list) or not file_paths:
        raise ValueError("At least one approved file path is required.")

    # 3. Validate every approved path before checking branch protection.
    approved_paths = []

    for file_path in file_paths:
        target = validate_file_path(root, file_path)
        relative_path = target.relative_to(root).as_posix()

        if relative_path not in approved_paths:
            approved_paths.append(relative_path)

    # 4. Generate the current change report.
    current_report = get_change_report(str(root))

    if not current_report["has_changes"]:
        raise ValueError("No approved changes are available to commit.")

    if not current_report["reviewable"]:
        raise ValueError(
            "Changes require manual review and cannot be committed automatically."
        )

    # 5. Require exact approval for every changed path.
    changed_paths = set(current_report["changed_paths"])

    if not set(approved_paths).issubset(changed_paths):
        raise ValueError(
            "One or more approved files are not currently changed."
        )

    if set(approved_paths) != changed_paths:
        raise ValueError(
            "Approved file paths do not exactly match the current changed files."
        )

    # 6. Validate the reviewed diff fingerprint.
    if (
        not isinstance(expected_diff_sha256, str)
        or not re.fullmatch(r"[a-fA-F0-9]{64}", expected_diff_sha256)
    ):
        raise ValueError(
            "A valid SHA-256 fingerprint from the approved review is required."
        )

    expected_diff_sha256 = expected_diff_sha256.lower()

    if current_report["diff_sha256"] != expected_diff_sha256:
        raise ValueError(
            "The Git diff has changed since review. "
            "Commit blocked; the changes must be reviewed again."
        )

    # 7. Preserve pre-existing staged changes.
    _ensure_no_preexisting_staged_changes(root)

    # 8. Reject protected branches before staging anything.
    current_branch = _ensure_branch_is_not_protected(root)

    # 9. Stage only explicitly approved paths.
    run_git(
        str(root),
        "--literal-pathspecs",
        "add",
        "-A",
        "--",
        *approved_paths,
    )

    # 10. Confirm that staging produced changes.
    staged_diff = run_git(
        str(root),
        "diff",
        "--cached",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
    )

    if not staged_diff:
        raise ValueError("No approved changes were staged.")

    # 11. Recheck the workspace after staging.
    staged_report = get_change_report(str(root))

    if (
        not staged_report["has_changes"]
        or not staged_report["reviewable"]
        or staged_report["diff_sha256"] != expected_diff_sha256
    ):
        raise ValueError(
            "The changes no longer match the reviewed diff after staging. "
            "Commit blocked; the changes must be reviewed again."
        )

    # 12. Verify that the staged paths exactly match approved paths.
    if set(staged_report["changed_paths"]) != set(approved_paths):
        raise ValueError(
            "Staged paths do not match the approved file paths. "
            "Commit blocked."
        )

    # 13. Verify the branch has not changed during the operation.
    latest_branch = run_git(
        str(root),
        "branch",
        "--show-current",
    )

    if latest_branch != current_branch or is_protected_branch(latest_branch):
        raise ValueError(
            "The current branch changed during commit preparation. "
            "Commit blocked."
        )

    # 14. Disable repository-controlled Git hooks for this commit.
    with tempfile.TemporaryDirectory(
        prefix="software-factory-empty-hooks-"
    ) as hooks_directory:
        run_git(
            str(root),
            "-c",
            f"core.hooksPath={hooks_directory}",
            "-c",
            "commit.gpgSign=false",
            "commit",
            "-m",
            commit_message.strip(),
        )

    commit_hash = run_git(
        str(root),
        "rev-parse",
        "HEAD",
    )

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
