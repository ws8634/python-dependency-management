"""Parser for Pipfile.lock (Pipenv) format."""

import json
from pathlib import Path
from typing import Any, Dict

from depharmony.errors import LockFileParseError
from depharmony.parsers import Dependency, DependencySource, LockFileResult


def parse_pipfile_lock(file_path: str | Path) -> LockFileResult:
    """Parse a Pipfile.lock file.

    Pipfile.lock is a JSON file with:
    - "_meta": Metadata about the lock file
    - "default": Production dependencies
    - "develop": Development dependencies

    For Pipenv, all entries in "default" are direct dependencies.
    """
    path = Path(file_path).resolve()

    try:
        with open(path, "r", encoding="utf-8") as f:
            data: Dict[str, Any] = json.load(f)
    except IOError as e:
        raise LockFileParseError(f"Failed to read Pipfile.lock: {e}") from e
    except json.JSONDecodeError as e:
        raise LockFileParseError(f"Invalid JSON in Pipfile.lock: {e}") from e

    all_deps: Dict[str, Dependency] = {}
    direct_deps: Dict[str, Dependency] = {}

    if "default" in data:
        for name, info in data["default"].items():
            version = info.get("version", "")
            if version.startswith("=="):
                version = version[2:]

            is_direct = True

            dep = Dependency(
                name=name,
                version=version,
                version_spec=info.get("version", ""),
                is_direct=is_direct,
                source=DependencySource.PIPENV,
            )

            all_deps[dep.normalized_name] = dep
            direct_deps[dep.normalized_name] = dep

    if "develop" in data:
        for name, info in data["develop"].items():
            version = info.get("version", "")
            if version.startswith("=="):
                version = version[2:]

            dep = Dependency(
                name=name,
                version=version,
                version_spec=info.get("version", ""),
                is_direct=False,
                source=DependencySource.PIPENV,
            )

            if dep.normalized_name not in all_deps:
                all_deps[dep.normalized_name] = dep

    return LockFileResult(
        source=DependencySource.PIPENV,
        path=str(path),
        direct_dependencies=direct_deps,
        all_dependencies=all_deps,
    )
