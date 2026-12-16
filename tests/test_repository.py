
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


def test_ignore_virtual_environment(tmp_path):
    venv = tmp_path / ".venv"
    venv.mkdir()
    (venv / "ignored.py").write_text("secret")

    files = list_files(str(tmp_path))

    assert ".venv/ignored.py" not in files
