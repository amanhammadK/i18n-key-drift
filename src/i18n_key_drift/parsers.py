from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from i18n_key_drift.models import LocaleCatalog, LocaleEntry

SUPPORTED_EXTENSIONS: tuple[str, ...] = (".json", ".po", ".properties")

_LOCALE_PREFIX_RE = re.compile(
    r"^(?:messages|strings|translations|locale)[_-]([a-zA-Z]{2,3}(?:[_-][a-zA-Z0-9]{2,4})*)$"
)

_JSON_TOKEN_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|\{|\}|\[|\]|:|,|\n',
    re.DOTALL,
)

_UNICODE_ESCAPE_RE = re.compile(r"\\u([0-9a-fA-F]{4})")


def _value_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    return type(value).__name__


def index_json_key_lines(text: str) -> dict[str, int]:
    """Return 1-based line numbers for flattened dot-separated JSON object keys."""
    key_lines: dict[str, int] = {}
    line = 1
    container_stack: list[str] = []  # "obj" or "arr"
    key_path: list[str] = []
    expecting_key_stack: list[bool] = []
    pending_key: str | None = None
    pending_line: int | None = None

    for match in _JSON_TOKEN_RE.finditer(text):
        tok = match.group(0)
        if tok == "\n":
            line += 1
            continue
        if tok == "{":
            if pending_key is not None:
                key_path.append(pending_key)
                if pending_line is not None:
                    key_lines[".".join(key_path)] = pending_line
                pending_key = None
                pending_line = None
            container_stack.append("obj")
            expecting_key_stack.append(True)
            continue
        if tok == "}":
            if container_stack and container_stack[-1] == "obj":
                container_stack.pop()
                expecting_key_stack.pop()
                if key_path:
                    key_path.pop()
            pending_key = None
            pending_line = None
            continue
        if tok == "[":
            if pending_key is not None:
                full = ".".join([*key_path, pending_key])
                if pending_line is not None:
                    key_lines[full] = pending_line
                key_path.append(pending_key)
                pending_key = None
                pending_line = None
            container_stack.append("arr")
            expecting_key_stack.append(False)
            continue
        if tok == "]":
            if container_stack and container_stack[-1] == "arr":
                container_stack.pop()
                expecting_key_stack.pop()
                if key_path and container_stack and container_stack[-1] == "obj":
                    key_path.pop()
            pending_key = None
            pending_line = None
            continue
        if tok == ":":
            if expecting_key_stack:
                expecting_key_stack[-1] = False
            continue
        if tok == ",":
            if container_stack and container_stack[-1] == "obj":
                if pending_key is not None and pending_line is not None:
                    full = ".".join([*key_path, pending_key])
                    key_lines.setdefault(full, pending_line)
                pending_key = None
                pending_line = None
                expecting_key_stack[-1] = True
            continue
        if tok.startswith('"'):
            line += tok.count("\n")
            if container_stack and container_stack[-1] == "obj" and expecting_key_stack[-1]:
                try:
                    decoded = json.loads(tok)
                except json.JSONDecodeError:
                    decoded = tok[1:-1]
                pending_key = str(decoded)
                pending_line = line
                full = ".".join([*key_path, pending_key])
                key_lines.setdefault(full, pending_line)
            else:
                if pending_key is not None and pending_line is not None:
                    full = ".".join([*key_path, pending_key])
                    key_lines.setdefault(full, pending_line)
                pending_key = None
                pending_line = None

    return key_lines


def flatten_json_data(
    data: Any,
    prefix: str = "",
) -> list[tuple[str, Any]]:
    """Flatten nested JSON dicts into (dot_key, value) pairs."""
    items: list[tuple[str, Any]] = []
    if isinstance(data, dict):
        if not data and prefix:
            items.append((prefix, {}))
            return items
        for k, v in data.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                items.extend(flatten_json_data(v, key))
            else:
                items.append((key, v))
    elif prefix:
        items.append((prefix, data))
    return items


def parse_json_file(
    file_path: Path,
    namespace: str = "",
) -> tuple[dict[str, LocaleEntry], list[tuple[str, int | None, str]]]:
    entries: dict[str, LocaleEntry] = {}
    errors: list[tuple[str, int | None, str]] = []
    try:
        text = file_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        errors.append((str(file_path), None, f"Failed to read file: {exc}"))
        return entries, errors

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        errors.append((str(file_path), exc.lineno, f"Invalid JSON: {exc.msg}"))
        return entries, errors

    if not isinstance(data, dict):
        errors.append(
            (
                str(file_path),
                1,
                f"Expected top-level JSON object, found {_value_type_name(data)}.",
            )
        )
        return entries, errors

    line_map = index_json_key_lines(text)
    for raw_key, value in flatten_json_data(data):
        full_key = f"{namespace}.{raw_key}" if namespace else raw_key
        entries[full_key] = LocaleEntry(
            key=full_key,
            value=value,
            value_type=_value_type_name(value),
            file_path=str(file_path),
            line=line_map.get(raw_key),
            namespace=namespace,
            raw_key=raw_key,
        )
    return entries, errors


def _unescape_po_string(raw: str) -> str:
    result: list[str] = []
    i = 0
    length = len(raw)
    while i < length:
        ch = raw[i]
        if ch == "\\" and i + 1 < length:
            nxt = raw[i + 1]
            if nxt == "n":
                result.append("\n")
            elif nxt == "t":
                result.append("\t")
            elif nxt == "r":
                result.append("\r")
            elif nxt == '"':
                result.append('"')
            elif nxt == "\\":
                result.append("\\")
            else:
                result.append("\\" + nxt)
            i += 2
        else:
            result.append(ch)
            i += 1
    return "".join(result)


def _extract_po_quoted(segment: str, file_path: Path, lineno: int) -> tuple[str | None, str | None]:
    stripped = segment.strip()
    if len(stripped) < 2 or not (stripped.startswith('"') and stripped.endswith('"')):
        return None, f"Malformed PO string literal at {file_path}:{lineno}"
    return _unescape_po_string(stripped[1:-1]), None


def parse_po_file(
    file_path: Path,
    namespace: str = "",
    *,
    is_base: bool = False,
) -> tuple[dict[str, LocaleEntry], list[tuple[str, int | None, str]]]:
    entries: dict[str, LocaleEntry] = {}
    errors: list[tuple[str, int | None, str]] = []
    try:
        lines = file_path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        errors.append((str(file_path), None, f"Failed to read file: {exc}"))
        return entries, errors

    msgctxt: str | None = None
    msgid: str | None = None
    msgid_plural: str | None = None
    msgstr: str | None = None
    msgstr_plurals: dict[int, str] = {}
    entry_line: int | None = None
    current_field: str | None = None
    current_plural_idx: int | None = None

    def flush() -> None:
        nonlocal msgctxt, msgid, msgid_plural, msgstr, msgstr_plurals
        nonlocal entry_line, current_field, current_plural_idx
        if msgid is None:
            return
        # Skip PO metadata header entry.
        if msgid == "" and msgctxt is None:
            msgctxt = None
            msgid = None
            msgid_plural = None
            msgstr = None
            msgstr_plurals = {}
            entry_line = None
            current_field = None
            current_plural_idx = None
            return

        base_id = f"{msgctxt}::{msgid}" if msgctxt else msgid
        if msgstr_plurals:
            for idx, val in sorted(msgstr_plurals.items()):
                raw_key = f"{base_id}[{idx}]"
                full_key = f"{namespace}.{raw_key}" if namespace else raw_key
                effective_val = val
                if is_base and effective_val == "":
                    effective_val = msgid if idx == 0 else (msgid_plural or msgid)
                entries[full_key] = LocaleEntry(
                    key=full_key,
                    value=effective_val,
                    value_type="str",
                    file_path=str(file_path),
                    line=entry_line,
                    namespace=namespace,
                    raw_key=raw_key,
                )
        else:
            raw_key = base_id
            full_key = f"{namespace}.{raw_key}" if namespace else raw_key
            effective_val = msgstr if msgstr is not None else ""
            if is_base and effective_val == "":
                effective_val = msgid
            entries[full_key] = LocaleEntry(
                key=full_key,
                value=effective_val,
                value_type="str",
                file_path=str(file_path),
                line=entry_line,
                namespace=namespace,
                raw_key=raw_key,
            )

        msgctxt = None
        msgid = None
        msgid_plural = None
        msgstr = None
        msgstr_plurals = {}
        entry_line = None
        current_field = None
        current_plural_idx = None

    plural_re = re.compile(r"^msgstr\[(\d+)\]\s+(.*)$")

    for lineno, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            flush()
            continue
        if stripped.startswith("#"):
            continue

        if stripped.startswith("msgctxt "):
            if msgid is not None:
                flush()
            text_val, err = _extract_po_quoted(stripped[len("msgctxt ") :], file_path, lineno)
            if err:
                errors.append((str(file_path), lineno, err))
                continue
            msgctxt = text_val
            entry_line = entry_line or lineno
            current_field = "msgctxt"
            current_plural_idx = None
            continue

        if stripped.startswith("msgid_plural "):
            text_val, err = _extract_po_quoted(stripped[len("msgid_plural ") :], file_path, lineno)
            if err:
                errors.append((str(file_path), lineno, err))
                continue
            msgid_plural = text_val
            current_field = "msgid_plural"
            current_plural_idx = None
            continue

        if stripped.startswith("msgid "):
            if msgid is not None and (msgstr is not None or msgstr_plurals):
                flush()
            text_val, err = _extract_po_quoted(stripped[len("msgid ") :], file_path, lineno)
            if err:
                errors.append((str(file_path), lineno, err))
                continue
            msgid = text_val
            entry_line = lineno
            current_field = "msgid"
            current_plural_idx = None
            continue

        plural_match = plural_re.match(stripped)
        if plural_match:
            idx = int(plural_match.group(1))
            text_val, err = _extract_po_quoted(plural_match.group(2), file_path, lineno)
            if err:
                errors.append((str(file_path), lineno, err))
                continue
            msgstr_plurals[idx] = text_val or ""
            entry_line = entry_line or lineno
            current_field = "msgstr_plural"
            current_plural_idx = idx
            continue

        if stripped.startswith("msgstr "):
            text_val, err = _extract_po_quoted(stripped[len("msgstr ") :], file_path, lineno)
            if err:
                errors.append((str(file_path), lineno, err))
                continue
            msgstr = text_val
            entry_line = lineno
            current_field = "msgstr"
            current_plural_idx = None
            continue

        if stripped.startswith('"'):
            text_val, err = _extract_po_quoted(stripped, file_path, lineno)
            if err:
                errors.append((str(file_path), lineno, err))
                continue
            assert text_val is not None
            if current_field == "msgctxt" and msgctxt is not None:
                msgctxt += text_val
            elif current_field == "msgid" and msgid is not None:
                msgid += text_val
            elif current_field == "msgid_plural" and msgid_plural is not None:
                msgid_plural += text_val
            elif current_field == "msgstr" and msgstr is not None:
                msgstr += text_val
            elif current_field == "msgstr_plural" and current_plural_idx is not None:
                msgstr_plurals[current_plural_idx] += text_val
            else:
                errors.append(
                    (str(file_path), lineno, "Unexpected string continuation outside PO entry.")
                )
            continue

        errors.append((str(file_path), lineno, f"Unrecognized PO directive: {stripped}"))

    flush()
    return entries, errors


def _unescape_properties_text(raw: str) -> str:
    raw = _UNICODE_ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)), raw)
    result: list[str] = []
    i = 0
    length = len(raw)
    while i < length:
        ch = raw[i]
        if ch == "\\" and i + 1 < length:
            nxt = raw[i + 1]
            if nxt == "n":
                result.append("\n")
            elif nxt == "r":
                result.append("\r")
            elif nxt == "t":
                result.append("\t")
            elif nxt == "f":
                result.append("\f")
            else:
                result.append(nxt)
            i += 2
        else:
            result.append(ch)
            i += 1
    return "".join(result)


def _has_unescaped_trailing_backslash(line: str) -> bool:
    count = 0
    idx = len(line) - 1
    while idx >= 0 and line[idx] == "\\":
        count += 1
        idx -= 1
    return count % 2 == 1


def parse_properties_file(
    file_path: Path,
    namespace: str = "",
) -> tuple[dict[str, LocaleEntry], list[tuple[str, int | None, str]]]:
    entries: dict[str, LocaleEntry] = {}
    errors: list[tuple[str, int | None, str]] = []
    try:
        try:
            text = file_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            text = file_path.read_text(encoding="latin-1")
    except OSError as exc:
        errors.append((str(file_path), None, f"Failed to read file: {exc}"))
        return entries, errors

    raw_lines = text.splitlines()
    logical_lines: list[tuple[int, str]] = []
    idx = 0
    while idx < len(raw_lines):
        start_lineno = idx + 1
        current = raw_lines[idx]
        stripped = current.lstrip()
        if not stripped or stripped.startswith("#") or stripped.startswith("!"):
            idx += 1
            continue
        buf = stripped
        while _has_unescaped_trailing_backslash(buf) and idx + 1 < len(raw_lines):
            buf = buf[:-1]
            idx += 1
            buf += raw_lines[idx].lstrip()
        logical_lines.append((start_lineno, buf))
        idx += 1

    for lineno, line in logical_lines:
        sep_idx = -1
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "\\":
                i += 2
                continue
            if ch in ("=", ":", " ", "\t", "\f"):
                sep_idx = i
                break
            i += 1

        if sep_idx == -1:
            raw_key = _unescape_properties_text(line)
            value = ""
        else:
            raw_key = _unescape_properties_text(line[:sep_idx])
            rest = line[sep_idx:]
            rest = rest.lstrip(" \t\f")
            if rest.startswith("=") or rest.startswith(":"):
                rest = rest[1:].lstrip(" \t\f")
            value = _unescape_properties_text(rest)

        full_key = f"{namespace}.{raw_key}" if namespace else raw_key
        entries[full_key] = LocaleEntry(
            key=full_key,
            value=value,
            value_type="str",
            file_path=str(file_path),
            line=lineno,
            namespace=namespace,
            raw_key=raw_key,
        )

    return entries, errors


def infer_locale_from_filename(path: Path) -> str:
    stem = path.stem
    match = _LOCALE_PREFIX_RE.match(stem)
    if match:
        return match.group(1)
    return stem


def _discover_locale_files(locales_dir: Path) -> dict[str, list[Path]]:
    """Discover locale files in flat or per-locale subdirectory layouts."""
    if not locales_dir.exists() or not locales_dir.is_dir():
        raise FileNotFoundError(f"Locales directory not found: {locales_dir}")

    discovered: dict[str, list[Path]] = {}

    # Check direct child files first (flat layout: en.json, es.json, messages_en.properties).
    direct_files = sorted(
        p for p in locales_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    for file_path in direct_files:
        locale = infer_locale_from_filename(file_path)
        discovered.setdefault(locale, []).append(file_path)

    # Check subdirectories (directory layout: en/common.json, en/LC_MESSAGES/messages.po).
    subdirs = sorted(p for p in locales_dir.iterdir() if p.is_dir() and not p.name.startswith("."))
    for subdir in subdirs:
        nested_files = sorted(
            p for p in subdir.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        if nested_files:
            discovered.setdefault(subdir.name, []).extend(nested_files)

    return discovered


def load_locale_catalogs(
    locales_dir: Path,
    base_locale: str = "en",
) -> dict[str, LocaleCatalog]:
    """Load all discovered locale catalogs from locales_dir."""
    locale_files = _discover_locale_files(locales_dir)
    catalogs: dict[str, LocaleCatalog] = {}

    for locale, files in sorted(locale_files.items()):
        entries: dict[str, LocaleEntry] = {}
        parse_errors: list[tuple[str, int | None, str]] = []
        formats_seen: set[str] = set()
        use_namespace = len(files) > 1
        locale_root = locales_dir / locale

        for file_path in files:
            ext = file_path.suffix.lower()
            namespace = ""
            if use_namespace:
                if locale_root.is_dir():
                    rel = file_path.relative_to(locale_root).with_suffix("")
                    namespace = ".".join(rel.parts)
                else:
                    namespace = file_path.stem

            if ext == ".json":
                formats_seen.add("json")
                parsed, errs = parse_json_file(file_path, namespace=namespace)
            elif ext == ".po":
                formats_seen.add("po")
                parsed, errs = parse_po_file(
                    file_path,
                    namespace=namespace,
                    is_base=(locale == base_locale),
                )
            elif ext == ".properties":
                formats_seen.add("properties")
                parsed, errs = parse_properties_file(file_path, namespace=namespace)
            else:
                continue

            entries.update(parsed)
            parse_errors.extend(errs)

        file_format = next(iter(formats_seen)) if len(formats_seen) == 1 else "mixed"
        catalogs[locale] = LocaleCatalog(
            locale=locale,
            files=[str(f) for f in files],
            file_format=file_format,
            entries=entries,
            parse_errors=parse_errors,
        )

    return catalogs
