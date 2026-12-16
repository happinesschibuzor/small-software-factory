
import json

import pytest

from small_software_factory.agents.tool_executor import execute_tool


def test_execute_list_files(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")

    result = execute_tool(
        "list_files",
        "{}",
        str(tmp_path),
    )

    assert "main.py" in json.loads(result)


def test_execute_read_file(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")

    result = execute_tool(
        "read_file",
        json.dumps({"file_path": "main.py"}),
        str(tmp_path),
    )

    assert result == "print('hello')"


def test_execute_write_file(tmp_path):
    result = execute_tool(
        "write_file",
        json.dumps(
            {
                "file_path": "main.py",
                "content": "print('hello')",
            }
        ),
        str(tmp_path),
    )

    assert "Successfully wrote" in result
    assert (tmp_path / "main.py").exists()


def test_reject_unknown_tool(tmp_path):
    with pytest.raises(ValueError, match="Unknown tool"):
        execute_tool(
            "unknown_tool",
            "{}",
            str(tmp_path),
        )


def test_reject_invalid_json(tmp_path):
    with pytest.raises(ValueError, match="invalid JSON"):
        execute_tool(
            "read_file",
            "{invalid json}",
            str(tmp_path),
        )


def test_reject_non_object_arguments(tmp_path):
    with pytest.raises(TypeError, match="JSON object"):
        execute_tool(
            "read_file",
            '["main.py"]',
            str(tmp_path),
        )


def test_reject_missing_arguments(tmp_path):
    with pytest.raises(ValueError, match="required schema"):
        execute_tool(
            "read_file",
            "{}",
            str(tmp_path),
        )


def test_reject_extra_arguments(tmp_path):
    with pytest.raises(ValueError, match="required schema"):
        execute_tool(
            "read_file",
            json.dumps(
                {
                    "file_path": "main.py",
                    "extra": "value",
                }
            ),
            str(tmp_path),
        )


def test_reject_non_string_arguments(tmp_path):
    with pytest.raises(TypeError, match="must be strings"):
        execute_tool(
            "read_file",
            json.dumps({"file_path": 123}),
            str(tmp_path),
        )


def test_reject_non_string_repository_path(tmp_path):
    with pytest.raises(TypeError, match="Repository path"):
        execute_tool(
            "list_files",
            "{}",
            123,
        )
