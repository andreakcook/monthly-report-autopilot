"""Load the cleaning rules and the text normalizers that both the M and the Python copy use.

The normalizers here have exact M twins in build_pbip.py (fnNormText, fnCompactName). If you
change one, change the other; tests/test_pbip.py checks the M still carries every alias.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "cleaning_rules.json"
EXPORTS_DIR = ROOT / "sample-data" / "exports"

# Characters treated as word breaks in headers, sites and programs. Same list as fnNormText in M.
SEPARATORS = " _-?#:./()"
_SEPARATOR_RE = re.compile("[" + re.escape(SEPARATORS) + "]+")


def norm_text(value: object) -> str:
    """Lowercase, treat separators as spaces, collapse runs: ' SERVICE ID ' and 'Service_ID' both become 'service id'."""
    if value is None:
        return ""
    return " ".join(part for part in _SEPARATOR_RE.split(str(value).strip().lower()) if part)


def compact_name(value: str) -> str:
    """Lowercase letters and digits only, for matching file names: 'ServiceLog_2026-06' -> 'servicelog202606'."""
    return re.sub(r"[^a-z0-9]", "", value.lower())


@lru_cache(maxsize=1)
def load_rules() -> dict:
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    for key in ("files", "header_aliases", "footer_markers", "sites", "programs", "unmapped_id"):
        if key not in rules:
            raise ValueError(f"cleaning_rules.json is missing '{key}'")
    return rules


def header_lookup(rules: dict) -> dict[str, str]:
    """Normalized alias -> canonical column name. Raises if one alias points at two columns."""
    lookup: dict[str, str] = {}
    for canonical, aliases in rules["header_aliases"].items():
        for alias in [canonical, *aliases]:
            key = norm_text(alias)
            if lookup.get(key, canonical) != canonical:
                raise ValueError(f"header alias '{alias}' maps to both {lookup[key]} and {canonical}")
            lookup[key] = canonical
    return lookup


def alias_lookup(items: list[dict], id_field: str) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for item in items:
        for alias in item["aliases"]:
            key = norm_text(alias)
            if lookup.get(key, item[id_field]) != item[id_field]:
                raise ValueError(f"alias '{alias}' maps to both {lookup[key]} and {item[id_field]}")
            lookup[key] = item[id_field]
    return lookup


def canonical_columns(rules: dict) -> list[str]:
    return list(rules["header_aliases"].keys())
