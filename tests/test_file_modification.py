
import pytest

from small_software_factory.tools.repository import (
    delete_file,
    read_file,
    replace_in_file,
    write_file,
)


def test_write_file(tmp_path):
    write_file(str(tmp_path), "hello.py", "print('Hello')")

    assert read_file(str(tmp_path), "hello.py") == "print('Hello')"


def test_replace_in_file(tmp_path):
    write_file(str(tmp_path), "hello.py", "print('Hello')")

    replace_in_file(
        str(tmp_path),
        "hello.py",
        "Hello",
        "World",
    )

    assert read_file(str(tmp_path), "hello.py") == "print('World')"


def test_delete_file(tmp_path):
    write_file(str(tmp_path), "hello.py", "print('Hello')")

    delete_file(str(tmp_path), "hello.py")

    assert not (tmp_path / "hello.py").exists()


def test_reject_path_traversal(tmp_path):
    with pytest.raises(ValueError):
        write_file(
            str(tmp_path),
            "../outside.py",
            "print('Not allowed')",
        )
