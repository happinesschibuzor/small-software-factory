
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


def test_create_file_in_subdirectory(tmp_path):
    write_file(
        str(tmp_path),
        "src/utils/helper.py",
        "def helper():\n    return True",
    )

    assert read_file(
        str(tmp_path),
        "src/utils/helper.py",
    ) == "def helper():\n    return True"


def test_reject_overwriting_sensitive_file(tmp_path):
    sensitive_file = tmp_path / ".env"
    sensitive_file.write_text("SECRET=value")

    with pytest.raises(ValueError, match="sensitive"):
        write_file(str(tmp_path), ".env", "NEW_SECRET=value")

    assert sensitive_file.read_text() == "SECRET=value"


def test_reject_deleting_sensitive_file(tmp_path):
    sensitive_file = tmp_path / "credentials.json"
    sensitive_file.write_text('{"password": "secret"}')

    with pytest.raises(ValueError, match="sensitive"):
        delete_file(str(tmp_path), "credentials.json")

    assert sensitive_file.exists()


def test_reject_empty_replacement(tmp_path):
    write_file(str(tmp_path), "hello.py", "print('Hello')")

    with pytest.raises(ValueError, match="cannot be empty"):
        replace_in_file(
            str(tmp_path),
            "hello.py",
            "",
            "World",
        )


def test_reject_ambiguous_replacement(tmp_path):
    write_file(
        str(tmp_path),
        "hello.py",
        "Hello World\nHello Again",
    )

    with pytest.raises(ValueError, match="multiple times"):
        replace_in_file(
            str(tmp_path),
            "hello.py",
            "Hello",
            "Goodbye",
        )


def test_reject_oversized_file(tmp_path):
    with pytest.raises(ValueError, match="maximum allowed size"):
        write_file(
            str(tmp_path),
            "large.txt",
            "x" * 200_001,
        )
