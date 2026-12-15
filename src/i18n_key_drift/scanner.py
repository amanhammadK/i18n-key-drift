from __future__ import annotations

import os
import re
from pathlib import Path

from i18n_key_drift.models import DEFAULT_EXCLUDE_DIRS, DEFAULT_SOURCE_EXTENSIONS

# Matches quoted string literals (single, double, or backtick) up to reasonable key length.
_QUOTED_STRING_RE = re.compile(
    r"""(?:'([^'\r\n]{1,200})'|"([^"\r\n]{1,200})"|`([^`\r\n]{1,200})`)"""
)

# Detects dynamic key prefix patterns such as `errors.${code}`, "errors." + code, f"errors.{code}".
_DYNAMIC_TEMPLATE_PREFIX_RE = re.compile(r"`([A-Za-z0-9_.:-]+?)\$\{")
_DYNAMIC_FSTRING_PREFIX_RE = re.compile(r"""[fF]['"]([A-Za-z0-9_.:-]+?)\{""")
_DYNAMIC_CONCAT_PREFIX_RE = re.compile(r"""['"]([A-Za-z0-9_.:-]+\.)['"]\s*\+""")


def _extract_references_from_text(text: str) -> tuple[set[str], set[str]]:
    """Return (exact_literals, dynamic_prefixes) discovered in source text."""
    literals: set[str] = set()
    prefixes: set[str] = set()

    for match in _QUOTED_STRING_RE.finditer(text):
        value = match.group(1) or match.group(2) or match.group(3)
        if value:
            literals.add(value)

    for match in _DYNAMIC_TEMPLATE_PREFIX_RE.finditer(text):
        prefixes.add(match.group(1))

    for match in _DYNAMIC_FSTRING_PREFIX_RE.finditer(text):
        prefixes.add(match.group(1))

    for match in _DYNAMIC_CONCAT_PREFIX_RE.finditer(text):
        prefixes.add(match.group(1))

    return literals, prefixes


def scan_unused_keys(
    base_keys: set[str],
    source_dir: Path,
    *,
    extensions: tuple[str, ...] = DEFAULT_SOURCE_EXTENSIONS,
    exclude_dirs: tuple[str, ...] = DEFAULT_EXCLUDE_DIRS,
) -> list[str]:
    """Scan source files under source_dir and return sorted base_keys not referenced."""
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")

    ext_set = {e.lower() for e in extensions}
    exclude_set = set(exclude_dirs)

    found_literals: set[str] = set()
    found_prefixes: set[str] = set()

    for root, dirs, files in os.walk(source_dir):
        dirs[:] = [d for d in dirs if d not in exclude_set and not d.startswith(".")]
        root_path = Path(root)
        for filename in files:
            file_path = root_path / filename
            if file_path.suffix.lower() not in ext_set:
                continue
            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            lits, prefs = _extract_references_from_text(content)
            found_literals.update(lits)
            found_prefixes.update(prefs)

    unused: list[str] = []
    for key in sorted(base_keys):
        if key in found_literals:
            continue
        # Also match namespace:key form (common in i18next when namespaces are separated by ':')
        if "." in key:
            colon_form = key.replace(".", ":", 1)
            if colon_form in found_literals:
                continue
        if any(key.startswith(prefix) for prefix in found_prefixes):
            continue
        unused.append(key)

    return unused
