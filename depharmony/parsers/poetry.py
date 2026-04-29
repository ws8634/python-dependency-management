"""Parser for poetry.lock (Poetry) format.

poetry.lock is a TOML file with:
- [[package]] sections for each locked package
- [metadata] section with dependencies info
- Optional [package.dependencies] for transitive dependencies

For Poetry, direct dependencies are those listed in pyproject.toml,
but we can infer them from the lock file by looking at packages that
are not listed as dependencies of other packages, or by checking
which packages have their versions constrained in the [metadata.dependencies]
or [metadata.files] sections.
"""

import tomllib
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from depharmony.errors import LockFileParseError
from depharmony.parsers import Dependency, DependencySource, LockFileResult


def parse_poetry_lock(file_path: str | Path) -> LockFileResult:
    """Parse a poetry.lock file.

    Poetry lock files are TOML format. For version 2.0+:
    - [[package]] lists all packages
    - [metadata.dependencies] lists direct dependencies
    - Each [package.dependencies] lists transitive dependencies

    For older versions, we need to infer direct dependencies.
    """
    path = Path(file_path).resolve()

    try:
        with open(path, "rb") as f:
            data: Dict[str, Any] = tomllib.load(f)
    except IOError as e:
        raise LockFileParseError(f"Failed to read poetry.lock: {e}") from e
    except tomllib.TOMLDecodeError as e:
        raise LockFileParseError(f"Invalid TOML in poetry.lock: {e}") from e

    packages: List[Dict[str, Any]] = data.get("package", [])

    all_deps: Dict[str, Dependency] = {}
    direct_deps: Dict[str, Dependency] = {}

    package_map: Dict[str, Dict[str, Any]] = {}
    for pkg in packages:
        name = pkg.get("name", "")
        from depharmony.normalizer import normalize_package_name

        normalized = normalize_package_name(name)
        package_map[normalized] = pkg

        version = pkg.get("version", "")
        dep = Dependency(
            name=name,
            version=version,
            is_direct=False,
            source=DependencySource.POETRY,
        )
        all_deps[normalized] = dep

    direct_candidates = detect_direct_dependencies_poetry(data, packages, package_map)

    for name in direct_candidates:
        if name in all_deps:
            all_deps[name].is_direct = True
            direct_deps[name] = all_deps[name]

    return LockFileResult(
        source=DependencySource.POETRY,
        path=str(path),
        direct_dependencies=direct_deps,
        all_dependencies=all_deps,
    )


def detect_direct_dependencies_poetry(
    data: Dict[str, Any],
    packages: List[Dict[str, Any]],
    package_map: Dict[str, Dict[str, Any]],
) -> Set[str]:
    """Detect direct dependencies from poetry.lock.

    Strategy:
    1. Check [metadata.dependencies] for direct dependencies (v2 format)
    2. Fallback: packages not listed as dependencies of any other package

    Note: [metadata.files] contains ALL packages, not just direct dependencies,
    so we should NOT use it for detecting direct dependencies.
    """
    from depharmony.normalizer import normalize_package_name

    direct_candidates: Set[str] = set()

    metadata = data.get("metadata", {})

    meta_deps = metadata.get("dependencies", {})
    for dep_name in meta_deps:
        normalized = normalize_package_name(dep_name)
        if dep_name != "python":
            direct_candidates.add(normalized)

    if direct_candidates:
        return direct_candidates

    all_dependency_names: Set[str] = set()
    for pkg in packages:
        deps = pkg.get("dependencies", {})
        for dep_name in deps:
            if dep_name != "python":
                normalized = normalize_package_name(dep_name)
                all_dependency_names.add(normalized)

    all_package_names = set(package_map.keys())
    root_packages = all_package_names - all_dependency_names

    return root_packages
