"""Package name normalization and alias mapping.

This module provides:
1. Normalization of package names according to PEP 503
2. Explicit alias mappings for packages that have different names across tools
"""

import re

from typing import Dict, FrozenSet, Tuple


PACKAGE_ALIASES: Dict[str, Tuple[str, ...]] = {
}


def normalize_package_name(name: str) -> str:
    """Normalize package name according to PEP 503.

    PEP 503 specifies that package names should be normalized by:
    - Converting to lowercase
    - Replacing all runs of the characters ., -, and _ with a single -
    """
    normalized = re.sub(r"[-_.]+", "-", name.lower())
    return normalized


def resolve_aliases(package_name: str) -> FrozenSet[str]:
    """Resolve all known aliases for a package name.

    Returns a frozen set containing:
    - The normalized package name
    - All known aliases for this package (if any)

    This allows comparing packages that may have different names across
    different dependency management tools.
    """
    normalized = normalize_package_name(package_name)
    
    aliases = {normalized}
    for canonical, alias_list in PACKAGE_ALIASES.items():
        if normalized == canonical or normalized in alias_list:
            aliases.add(canonical)
            aliases.update(alias_list)
    
    return frozenset(aliases)


def packages_match(name1: str, name2: str) -> bool:
    """Check if two package names refer to the same package.

    This considers both PEP 503 normalization and explicit alias mappings.
    """
    set1 = resolve_aliases(name1)
    set2 = resolve_aliases(name2)
    return bool(set1 & set2)


def get_all_known_aliases() -> Dict[str, Tuple[str, ...]]:
    """Return all known package aliases for review/inspection."""
    return PACKAGE_ALIASES.copy()
