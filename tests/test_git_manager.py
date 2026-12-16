

from small_software_factory.git_manager import (
    get_change_report,
    initialize_git_repository,
)


def test_initialize_git_repository(tmp_path):
    (tmp_path / "app.py").write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )

    result = initialize_git_repository(str(tmp_path))

    assert "initialized" in result.lower()
    assert (tmp_path / ".git").exists()


def test_detect_modified_file(tmp_path):
    app_file = tmp_path / "app.py"

    app_file.write_text(
        "def add(a, b):\n    return a + b\n",
        encoding="utf-8",
    )

    initialize_git_repository(str(tmp_path))

    app_file.write_text(
        "def add(a, b):\n    return a + b\n\n"
        "def subtract(a, b):\n    return a - b\n",
        encoding="utf-8",
    )

    report = get_change_report(str(tmp_path))

    assert report["has_changes"] is True
    assert report["total_changes"] == 1
    assert "app.py" in report["changes"]["modified"]
    assert "subtract" in report["diff"]


def test_detect_added_file(tmp_path):
    (tmp_path / "app.py").write_text(
        "print('Hello')\n",
        encoding="utf-8",
    )

    initialize_git_repository(str(tmp_path))

    (tmp_path / "utils.py").write_text(
        "def greet():\n    return 'Hello'\n",
        encoding="utf-8",
    )

    report = get_change_report(str(tmp_path))

    assert "utils.py" in report["changes"]["added"]


def test_detect_deleted_file(tmp_path):
    app_file = tmp_path / "app.py"

    app_file.write_text(
        "print('Hello')\n",
        encoding="utf-8",
    )

    initialize_git_repository(str(tmp_path))

    app_file.unlink()

    report = get_change_report(str(tmp_path))

    assert "app.py" in report["changes"]["deleted"]


def test_no_changes(tmp_path):
    (tmp_path / "app.py").write_text(
        "print('Hello')\n",
        encoding="utf-8",
    )

    initialize_git_repository(str(tmp_path))

    report = get_change_report(str(tmp_path))

    assert report["has_changes"] is False
    assert report["total_changes"] == 0
    assert report["diff"] == ""


def test_invalid_repository(tmp_path):
    empty_directory = tmp_path / "empty"
    empty_directory.mkdir()

    try:
        get_change_report(str(empty_directory))
    except ValueError as error:
        assert "not a Git repository" in str(error)
    else:
        raise AssertionError("Expected ValueError")
