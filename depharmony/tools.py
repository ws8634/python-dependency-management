"""Tool availability checking for depharmony."""

import shutil
import os
from typing import List, Tuple


REQUIRED_TOOLS = ["pipenv", "poetry"]


def check_tool_available(tool_name: str, path_env: str | None = None) -> Tuple[bool, str | None]:
    """Check if a tool is available in PATH.

    Args:
        tool_name: Name of the tool to check
        path_env: Optional PATH environment variable to use instead of os.environ

    Returns:
        Tuple of (is_available, found_path)
    """
    if path_env is not None:
        original_path = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = path_env
            found = shutil.which(tool_name)
        finally:
            if original_path is not None:
                os.environ["PATH"] = original_path
            elif "PATH" in os.environ:
                del os.environ["PATH"]
    else:
        found = shutil.which(tool_name)

    return (found is not None, found)


def check_all_tools_available(path_env: str | None = None) -> Tuple[bool, List[str]]:
    """Check if all required tools are available.

    Args:
        path_env: Optional PATH environment variable to use

    Returns:
        Tuple of (all_available, list of missing tools)
    """
    missing_tools = []
    for tool in REQUIRED_TOOLS:
        available, _ = check_tool_available(tool, path_env)
        if not available:
            missing_tools.append(tool)

    return (len(missing_tools) == 0, missing_tools)
