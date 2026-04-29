"""Parsers for different dependency lock file formats."""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Dict, Optional


class DependencySource(Enum):
    """Source of dependency definition."""

    REQUIREMENTS = auto()
    PIPENV = auto()
    POETRY = auto()


@dataclass
class Dependency:
    """Represents a single dependency."""

    name: str
    version: str
    version_spec: Optional[str] = None
    is_direct: bool = False
    source: Optional[DependencySource] = None

    @property
    def normalized_name(self) -> str:
        """Get normalized package name."""
        from depharmony.normalizer import normalize_package_name

        return normalize_package_name(self.name)


@dataclass
class LockFileResult:
    """Result of parsing a lock file."""

    source: DependencySource
    path: str
    direct_dependencies: Dict[str, Dependency]
    all_dependencies: Dict[str, Dependency]
