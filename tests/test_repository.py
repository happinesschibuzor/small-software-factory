
import os

import pytest

from small_software_factory.tools.repository import (
    list_files,
    read_file,
    validate_repository_path,
)


def test_list_files(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")

    files = list_files(str(tmp_path))

    assert "main.py" in files


def test_read_file(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")

    content = read_file(str(tmp_path), "main.py")

    assert content == "print('hello')"


def test_reject_path_outside_repository(tmp_path):
    with pytest.raises(ValueError):
        validate_repository_path(str(tmp_path), "../secret.txt")


def test_reject_absolute_path(tmp_path):
    outside = tmp_path.parent / "outside.txt"

    with pytest.raises(ValueError, match="Absolute paths"):
        validate_repository_path(str(tmp_path), str(outside))


def test_reject_embedded_path_traversal(tmp_path):
    with pytest.raises(ValueError, match="Path traversal"):
        validate_repository_path(
            str(tmp_path),
            "folder/../secret.txt",
        )


def test_ignore_virtual_environment(tmp_path):
    venv = tmp_path / ".venv"
    venv.mkdir()

    (venv / "ignored.py").write_text("secret")

    files = list_files(str(tmp_path))

    assert ".venv/ignored.py" not in files


@pytest.mark.parametrize(
    "filename",
    [
        ".env",
        ".env.local",
        ".env.production",
        "credentials.json",
        "secrets.json",
        "id_rsa",
        "id_ed25519",
        "private.pem",
        "server.key",
        "certificate.p12",
        "certificate.pfx",
    ],
)
def test_sensitive_files_are_not_listed_or_read(tmp_path, filename):
    sensitive_file = tmp_path / filename
    sensitive_file.write_text("secret")

    files = list_files(str(tmp_path))

    assert filename not in files

    with pytest.raises(ValueError, match="sensitive"):
        read_file(str(tmp_path), filename)


def test_reject_symlink_outside_repository(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret")

    link = tmp_path / "linked.txt"

    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic link creation is unavailable.")

    with pytest.raises(ValueError, match="Symbolic links"):
        read_file(str(tmp_path), "linked.txt")


def test_list_files_does_not_follow_symlink_directories(tmp_path):
    outside = tmp_path.parent / "outside_folder"
    outside.mkdir(exist_ok=True)

    (outside / "secret.txt").write_text("secret")

    link = tmp_path / "linked_folder"

    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic link creation is unavailable.")

    files = list_files(str(tmp_path))

    assert "linked_folder/secret.txt" not in files


def test_reject_hard_link(tmp_path):
    original = tmp_path / "original.txt"
    linked = tmp_path / "linked.txt"

    original.write_text("shared content")

    try:
        os.link(original, linked)
    except (OSError, NotImplementedError):
        pytest.skip("Hard-link creation is unavailable.")

    with pytest.raises(ValueError, match="Hard links"):
        read_file(str(tmp_path), "original.txt")
