
import json

from small_software_factory.tools.repository import (
    delete_file,
    list_files,
    read_file,
    replace_in_file,
    write_file,
)

TOOL_ARGUMENTS = {
    "list_files": set(),
    "read_file": {"file_path"},
    "write_file": {"file_path", "content"},
    "replace_in_file": {
        "file_path",
        "old_text",
        "new_text",
    },
    "delete_file": {"file_path"},
}


def execute_tool(
    tool_name: str,
    arguments: str,
    repository_path: str,
) -> str:
    """Validate and execute an agent-requested repository tool."""

    if tool_name not in TOOL_ARGUMENTS:
        raise ValueError(f"Unknown tool: {tool_name}")

    if not isinstance(arguments, str):
        raise TypeError("Tool arguments must be a JSON string.")

    try:
        args = json.loads(arguments)
    except json.JSONDecodeError as exc:
        raise ValueError("Tool arguments contain invalid JSON.") from exc

    if not isinstance(args, dict):
        raise TypeError("Tool arguments must be a JSON object.")

    expected_keys = TOOL_ARGUMENTS[tool_name]
    actual_keys = set(args)

    if actual_keys != expected_keys:
        missing = expected_keys - actual_keys
        unexpected = actual_keys - expected_keys

        details = []

        if missing:
            details.append(f"Missing arguments: {sorted(missing)}")

        if unexpected:
            details.append(
                f"Unexpected arguments: {sorted(unexpected)}"
            )

        raise ValueError(
            "Arguments do not match the required schema. "
            + "; ".join(details)
        )

    if not all(isinstance(value, str) for value in args.values()):
        raise TypeError("All tool argument values must be strings.")

    if not isinstance(repository_path, str):
        raise TypeError("Repository path must be a string.")

    if not repository_path:
        raise ValueError("Repository path cannot be empty.")

    if tool_name == "list_files":
        result = list_files(repository_path)

    elif tool_name == "read_file":
        result = read_file(repository_path, args["file_path"])

    elif tool_name == "write_file":
        result = write_file(
            repository_path,
            args["file_path"],
            args["content"],
        )

    elif tool_name == "replace_in_file":
        result = replace_in_file(
            repository_path,
            args["file_path"],
            args["old_text"],
            args["new_text"],
        )

    elif tool_name == "delete_file":
        result = delete_file(repository_path, args["file_path"])

    else:
        raise ValueError(f"Unknown tool: {tool_name}")

    if isinstance(result, list):
        return json.dumps(result)

    return str(result)
