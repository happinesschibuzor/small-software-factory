
import os
from pathlib import Path, PureWindowsPath

IGNORED_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "build",
}

SENSITIVE_FILENAMES = {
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

MAX_FILE_SIZE = 200_000
MAX_LISTED_FILES = 5_000


def _is_sensitive_file(path: Path) -> bool:
    """Return whether a file matches a sensitive filename or extension."""

    filename = path.name.lower()

    if filename in SENSITIVE_FILENAMES:
        return True

    if filename.startswith(".env."):
        return True

    return path.suffix.lower() in SENSITIVE_EXTENSIONS


def _reject_hard_link(path: Path) -> None:
    """Reject files with multiple hard links."""

    if not path.exists() or not path.is_file():
        return

    try:
        link_count = path.stat().st_nlink
    except OSError as exc:
        raise ValueError("Unable to inspect file link information.") from exc

    if link_count > 1:
        raise ValueError("Hard links are not allowed.")


def validate_repository_path(
    repository_path: str,
    file_path: str | None = None,
) -> Path:
    """Validate and resolve a path within a repository."""

    if not isinstance(repository_path, str):
        raise TypeError("Repository path must be a string.")

    if not repository_path or "\x00" in repository_path:
        raise ValueError("Invalid repository path.")

    root = Path(repository_path).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"Invalid repository directory: {root}")

    if file_path is None:
        return root

    if not isinstance(file_path, str):
        raise TypeError("File path must be a string.")

    if not file_path or "\x00" in file_path:
        raise ValueError("Invalid file path.")

    windows_path = PureWindowsPath(file_path)
    relative_path = Path(file_path)

    if relative_path.is_absolute() or windows_path.is_absolute():
        raise ValueError("Absolute paths are not allowed.")

    if windows_path.drive or windows_path.root:
        raise ValueError("Absolute paths are not allowed.")

    normalized_parts = file_path.replace("\\", "/").split("/")

    if ".." in normalized_parts:
        raise ValueError("Path traversal is not allowed.")

    if any(part in IGNORED_DIRS for part in normalized_parts):
        raise ValueError("Access to restricted directories is not allowed.")

    target = root / relative_path
    current = root

    for part in relative_path.parts:
        current = current / part

        if current.is_symlink():
            raise ValueError("Symbolic links are not allowed.")

    try:
        resolved_target = target.resolve()
        resolved_target.relative_to(root)
    except (ValueError, OSError):
        raise ValueError(
            "Access outside the repository is not allowed."
        ) from None

    if _is_sensitive_file(resolved_target):
        raise ValueError("Access to sensitive files is not allowed.")

    _reject_hard_link(resolved_target)

    return resolved_target


def list_files(repository_path: str) -> list[str]:
    """List repository files while excluding restricted files and folders."""

    root = validate_repository_path(repository_path)
    files = []

    for current_root, directories, filenames in os.walk(
        root,
        topdown=True,
        followlinks=False,
    ):
        current_path = Path(current_root)

        directories[:] = [
            directory
            for directory in directories
            if directory not in IGNORED_DIRS
            and not (current_path / directory).is_symlink()
        ]

        for filename in filenames:
            file_path = current_path / filename

            if file_path.is_symlink():
                continue

            if _is_sensitive_file(file_path):
                continue

            try:
                _reject_hard_link(file_path)
            except (OSError, ValueError):
                continue

            if not file_path.is_file():
                continue

            relative_path = file_path.relative_to(root).as_posix()
            files.append(relative_path)

            if len(files) > MAX_LISTED_FILES:
                raise ValueError(
                    "Repository contains too many files to inspect."
                )

    return sorted(files)


def read_file(repository_path: str, file_path: str) -> str:
    """Read a repository file."""

    target = validate_repository_path(repository_path, file_path)

    if not target.exists() or not target.is_file():
        raise ValueError("File does not exist.")

    if target.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("File exceeds the maximum allowed size.")

    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("File is not valid UTF-8 text.") from exc
    except OSError as exc:
        raise ValueError("Unable to read file.") from exc


def write_file(
    repository_path: str,
    file_path: str,
    content: str,
) -> str:
    """Create or update a repository file."""

    if not isinstance(content, str):
        raise TypeError("File content must be a string.")

    if len(content.encode("utf-8")) > MAX_FILE_SIZE:
        raise ValueError(
            "File content exceeds the maximum allowed size."
        )

    target = validate_repository_path(repository_path, file_path)

    if target.exists() and not target.is_file():
        raise ValueError("Target path is not a regular file.")

    target.parent.mkdir(parents=True, exist_ok=True)

    target = validate_repository_path(repository_path, file_path)

    if target.exists() and not target.is_file():
        raise ValueError("Target path is not a regular file.")

    try:
        target.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise ValueError("Unable to write file.") from exc

    return f"Successfully wrote {file_path}."


def replace_in_file(
    repository_path: str,
    file_path: str,
    old_text: str,
    new_text: str,
) -> str:
    """Replace one exact occurrence of text in a repository file."""

    if not isinstance(old_text, str) or not isinstance(new_text, str):
        raise TypeError("Replacement values must be strings.")

    if not old_text:
        raise ValueError("The text to replace cannot be empty.")

    target = validate_repository_path(repository_path, file_path)

    if not target.exists() or not target.is_file():
        raise ValueError("File does not exist.")

    if target.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("File exceeds the maximum allowed size.")

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("File is not valid UTF-8 text.") from exc

    occurrences = content.count(old_text)

    if occurrences == 0:
        raise ValueError("The text to replace was not found.")

    if occurrences > 1:
        raise ValueError("The text to replace appears multiple times.")

    updated_content = content.replace(old_text, new_text, 1)

    if len(updated_content.encode("utf-8")) > MAX_FILE_SIZE:
        raise ValueError(
            "Updated file exceeds the maximum allowed size."
        )

    target = validate_repository_path(repository_path, file_path)

    try:
        target.write_text(updated_content, encoding="utf-8")
    except OSError as exc:
        raise ValueError("Unable to update file.") from exc

    return f"Successfully updated {file_path}."


def delete_file(repository_path: str, file_path: str) -> str:
    """Delete a repository file."""

    target = validate_repository_path(repository_path, file_path)

    if not target.exists() or not target.is_file():
        raise ValueError("File does not exist.")

    try:
        target.unlink()
    except OSError as exc:
        raise ValueError("Unable to delete file.") from exc

    return f"Successfully deleted {file_path}."
