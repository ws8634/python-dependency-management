"""Core dependency consistency checker."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from depharmony.errors import LockFileNotFoundError
from depharmony.normalizer import normalize_package_name, packages_match
from depharmony.parsers import Dependency, DependencySource, LockFileResult
from depharmony.parsers.pipfile import parse_pipfile_lock
from depharmony.parsers.poetry import parse_poetry_lock
from depharmony.parsers.requirements import parse_requirements_lock


@dataclass
class Mismatch:
    """Represents a dependency mismatch between tracks."""

    package: str
    issue: str
    source: Optional[str] = None


@dataclass
class ConsistencyResult:
    """Result of dependency consistency check."""

    consistent: bool
    requirements_direct: Dict[str, Dependency] = field(default_factory=dict)
    pipenv_direct: Dict[str, Dependency] = field(default_factory=dict)
    poetry_direct: Dict[str, Dependency] = field(default_factory=dict)
    missing_packages: List[str] = field(default_factory=list)
    extra_packages: List[Mismatch] = field(default_factory=list)
    version_mismatches: List[Mismatch] = field(default_factory=list)
    requirements_path: str = ""
    pipenv_path: str = ""
    poetry_path: str = ""

    def to_human_readable(self) -> str:
        """Generate human-readable summary."""
        lines = []

        if self.consistent:
            lines.append("✓ All three tracks are consistent at normalized package name level.")
            lines.append("")
            lines.append("Direct dependencies across all tracks:")
            for name, dep in sorted(self.requirements_direct.items()):
                lines.append(f"  - {dep.name}: {dep.version}")
            return "\n".join(lines)

        lines.append("✗ Dependency mismatch detected between tracks.")
        lines.append("")

        if self.missing_packages:
            lines.append("Missing packages in some tracks:")
            for pkg in sorted(self.missing_packages):
                lines.append(f"  - {pkg}")
            lines.append("")

        if self.extra_packages:
            lines.append("Extra packages present in only some tracks:")
            for mismatch in sorted(self.extra_packages, key=lambda m: m.package):
                lines.append(f"  - {mismatch.package}: {mismatch.issue}")
            lines.append("")

        if self.version_mismatches:
            lines.append("Version mismatches (major version):")
            for mismatch in sorted(self.version_mismatches, key=lambda m: m.package):
                lines.append(f"  - {mismatch.package}: {mismatch.issue}")
            lines.append("")

        lines.append("Requirements track direct dependencies:")
        for name, dep in sorted(self.requirements_direct.items()):
            lines.append(f"  - {dep.name}: {dep.version}")

        lines.append("")
        lines.append("Pipenv track direct dependencies:")
        for name, dep in sorted(self.pipenv_direct.items()):
            lines.append(f"  - {dep.name}: {dep.version}")

        lines.append("")
        lines.append("Poetry track direct dependencies:")
        for name, dep in sorted(self.poetry_direct.items()):
            lines.append(f"  - {dep.name}: {dep.version}")

        return "\n".join(lines)

    def to_json(self) -> str:
        """Generate JSON output."""
        output = {
            "consistent": self.consistent,
            "requirements": {
                "path": self.requirements_path,
                "direct_dependencies": {
                    dep.name: {
                        "version": dep.version,
                        "version_spec": dep.version_spec,
                        "normalized_name": dep.normalized_name,
                    }
                    for dep in self.requirements_direct.values()
                },
            },
            "pipenv": {
                "path": self.pipenv_path,
                "direct_dependencies": {
                    dep.name: {
                        "version": dep.version,
                        "version_spec": dep.version_spec,
                        "normalized_name": dep.normalized_name,
                    }
                    for dep in self.pipenv_direct.values()
                },
            },
            "poetry": {
                "path": self.poetry_path,
                "direct_dependencies": {
                    dep.name: {
                        "version": dep.version,
                        "version_spec": dep.version_spec,
                        "normalized_name": dep.normalized_name,
                    }
                    for dep in self.poetry_direct.values()
                },
            },
            "issues": [],
        }

        for pkg in self.missing_packages:
            output["issues"].append(
                {"type": "missing_package", "package": pkg, "message": f"Package missing in some tracks: {pkg}"}
            )

        for mismatch in self.extra_packages:
            output["issues"].append(
                {
                    "type": "extra_package",
                    "package": mismatch.package,
                    "message": mismatch.issue,
                    "source": mismatch.source,
                }
            )

        for mismatch in self.version_mismatches:
            output["issues"].append(
                {
                    "type": "version_mismatch",
                    "package": mismatch.package,
                    "message": mismatch.issue,
                    "source": mismatch.source,
                }
            )

        return json.dumps(output, indent=2, ensure_ascii=False)


def find_lock_files(project_dir: str) -> Dict[DependencySource, str]:
    """Find lock files in the project directory.

    Looks for:
    - requirements.txt or requirements-lock.txt
    - Pipfile.lock
    - poetry.lock
    """
    path = Path(project_dir).resolve()
    found: Dict[DependencySource, str] = {}

    requirements_paths = [
        path / "requirements.txt",
        path / "requirements-lock.txt",
        path / "requirements.lock",
    ]
    for req_path in requirements_paths:
        if req_path.exists() and req_path.is_file():
            found[DependencySource.REQUIREMENTS] = str(req_path)
            break

    pipfile_lock = path / "Pipfile.lock"
    if pipfile_lock.exists() and pipfile_lock.is_file():
        found[DependencySource.PIPENV] = str(pipfile_lock)

    poetry_lock = path / "poetry.lock"
    if poetry_lock.exists() and poetry_lock.is_file():
        found[DependencySource.POETRY] = str(poetry_lock)

    return found


def get_major_version(version: str) -> Optional[str]:
    """Extract major version from a version string.

    Returns the major version component, e.g.:
    - "2.31.0" -> "2"
    - "~=2.31" -> "2"
    - ">=2.24,<3" -> "2"
    - "1.0.0a1" -> "1"
    """
    version = version.strip()

    if not version:
        return None

    if version.startswith("=="):
        version = version[2:]
    elif version.startswith("~="):
        version = version[2:]
    elif version.startswith(">="):
        version = version[2:]
    elif version.startswith(">"):
        version = version[1:]

    match = version.split(".")[0]
    if match:
        num_match = "".join([c for c in match if c.isdigit()])
        if num_match:
            return num_match
    return None


def check_consistency(
    requirements_path: Optional[str] = None,
    pipenv_path: Optional[str] = None,
    poetry_path: Optional[str] = None,
    project_dir: Optional[str] = None,
) -> ConsistencyResult:
    """Check consistency across all three dependency tracks.

    Args:
        requirements_path: Path to requirements.txt (optional, auto-detected if None)
        pipenv_path: Path to Pipfile.lock (optional, auto-detected if None)
        poetry_path: Path to poetry.lock (optional, auto-detected if None)
        project_dir: Directory to search for lock files if paths not provided

    Returns:
        ConsistencyResult with check results
    """
    if project_dir is None:
        project_dir = "."

    found_files = find_lock_files(project_dir)

    if requirements_path is None:
        requirements_path = found_files.get(DependencySource.REQUIREMENTS)
    if pipenv_path is None:
        pipenv_path = found_files.get(DependencySource.PIPENV)
    if poetry_path is None:
        poetry_path = found_files.get(DependencySource.POETRY)

    if not requirements_path:
        raise LockFileNotFoundError("requirements.txt not found. Please provide --requirements-path.")
    if not pipenv_path:
        raise LockFileNotFoundError("Pipfile.lock not found. Please provide --pipenv-path.")
    if not poetry_path:
        raise LockFileNotFoundError("poetry.lock not found. Please provide --poetry-path.")

    req_result = parse_requirements_lock(requirements_path)
    pipenv_result = parse_pipfile_lock(pipenv_path)
    poetry_result = parse_poetry_lock(poetry_path)

    result = ConsistencyResult(
        consistent=True,
        requirements_direct=req_result.direct_dependencies,
        pipenv_direct=pipenv_result.direct_dependencies,
        poetry_direct=poetry_result.direct_dependencies,
        requirements_path=requirements_path,
        pipenv_path=pipenv_path,
        poetry_path=poetry_path,
    )

    all_normalized_names: Set[str] = set()
    all_normalized_names.update(req_result.direct_dependencies.keys())
    all_normalized_names.update(pipenv_result.direct_dependencies.keys())
    all_normalized_names.update(poetry_result.direct_dependencies.keys())

    for normalized_name in all_normalized_names:
        in_req = normalized_name in req_result.direct_dependencies
        in_pipenv = normalized_name in pipenv_result.direct_dependencies
        in_poetry = normalized_name in poetry_result.direct_dependencies

        if not (in_req and in_pipenv and in_poetry):
            result.consistent = False
            missing_in = []
            if not in_req:
                missing_in.append("requirements")
            if not in_pipenv:
                missing_in.append("pipenv")
            if not in_poetry:
                missing_in.append("poetry")

            pkg_name = normalized_name
            if in_req:
                pkg_name = req_result.direct_dependencies[normalized_name].name
            elif in_pipenv:
                pkg_name = pipenv_result.direct_dependencies[normalized_name].name
            elif in_poetry:
                pkg_name = poetry_result.direct_dependencies[normalized_name].name

            result.missing_packages.append(f"{pkg_name} (missing in: {', '.join(missing_in)})")

        if in_req and in_pipenv and in_poetry:
            req_dep = req_result.direct_dependencies[normalized_name]
            pipenv_dep = pipenv_result.direct_dependencies[normalized_name]
            poetry_dep = poetry_result.direct_dependencies[normalized_name]

            req_major = get_major_version(req_dep.version)
            pipenv_major = get_major_version(pipenv_dep.version)
            poetry_major = get_major_version(poetry_dep.version)

            if req_major and pipenv_major and poetry_major:
                if not (req_major == pipenv_major == poetry_major):
                    result.consistent = False
                    result.version_mismatches.append(
                        Mismatch(
                            package=req_dep.name,
                            issue=(
                                f"Major version mismatch: "
                                f"requirements={req_dep.version}, "
                                f"pipenv={pipenv_dep.version}, "
                                f"poetry={poetry_dep.version}"
                            ),
                        )
                    )

    return result
