
import json

from small_software_factory.tools.repository import (
    delete_file,
    list_files,
    read_file,
    replace_in_file,
    write_file,
)


def execute_tool(
    tool_name: str,
    arguments: str,
    repository_path: str,
) -> str:
    """Execute an agent-requested repository tool."""

    args = json.loads(arguments)

    if tool_name == "list_files":
        result = list_files(repository_path)

    elif tool_name == "read_file":
        result = read_file(
            repository_path,
            args["file_path"],
        )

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
        result = delete_file(
            repository_path,
            args["file_path"],
        )

    else:
        raise ValueError(f"Unknown tool: {tool_name}")

    if isinstance(result, list):
        return json.dumps(result)

    return str(result)
