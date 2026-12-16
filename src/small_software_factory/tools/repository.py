
from pathlib import Path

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

MAX_FILE_SIZE = 200_000


def validate_repository_path(
    repository_path: str,
    file_path: str | None = None,
) -> Path:
    """Resolve a path and ensure it stays inside the repository."""

    root = Path(repository_path).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"Invalid repository directory: {root}")

    if file_path is None:
        return root

    target = (root / file_path).resolve()

    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError(
            "Access outside the repository is not allowed."
        ) from None

    if any(
        part in IGNORED_DIRS
        for part in target.relative_to(root).parts
    ):
        raise ValueError(
            "Access to restricted directories is not allowed."
        )

    return target


def list_files(repository_path: str) -> list[str]:
    """List repository files while excluding generated directories."""

    root = validate_repository_path(repository_path)

    files = []

    for path in root.rglob("*"):
        if any(
            part in IGNORED_DIRS
            for part in path.relative_to(root).parts
        ):
            continue

        if path.is_file():
            files.append(path.relative_to(root).as_posix())

    return sorted(files)


def read_file(repository_path: str, file_path: str) -> str:
    """Read a text file from inside the repository."""

    target = validate_repository_path(repository_path, file_path)

    if not target.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    if target.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("File is too large to inspect.")

    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError(
            "This file is not a supported UTF-8 text file."
        ) from None


def write_file(
    repository_path: str,
    file_path: str,
    content: str,
) -> str:
    """Create or overwrite a file inside the repository."""

    if not isinstance(content, str):
        raise ValueError(  # noqa: TRY004 - Preserve the repository tool validation contract.
            "File content must be a string."
        )

    if len(content.encode("utf-8")) > MAX_FILE_SIZE:
        raise ValueError(
            "File content exceeds the maximum allowed size."
        )

    target = validate_repository_path(repository_path, file_path)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")

    return f"Successfully wrote file: {file_path}"


def replace_in_file(
    repository_path: str,
    file_path: str,
    old_text: str,
    new_text: str,
) -> str:
    """Replace an exact text occurrence in an existing file."""

    target = validate_repository_path(repository_path, file_path)

    if not target.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    if target.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("File is too large to modify.")

    content = read_file(repository_path, file_path)

    occurrences = content.count(old_text)

    if occurrences == 0:
        raise ValueError("The text to replace was not found.")

    if occurrences > 1:
        raise ValueError(
            "The text appears multiple times. Provide a more specific match."
        )

    updated_content = content.replace(old_text, new_text, 1)

    if len(updated_content.encode("utf-8")) > MAX_FILE_SIZE:
        raise ValueError(
            "Updated file exceeds the maximum allowed size."
        )

    target.write_text(updated_content, encoding="utf-8")

    return f"Successfully updated file: {file_path}"


def delete_file(repository_path: str, file_path: str) -> str:
    """Delete a file inside the repository."""

    target = validate_repository_path(repository_path, file_path)

    if not target.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    target.unlink()

    return f"Successfully deleted file: {file_path}"
