from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from i18n_key_drift.parsers import (
    _discover_locale_files,
    parse_po_file,
    parse_properties_file,
)


@dataclass(frozen=True)
class FileSyncResult:
    locale: str
    file_path: str
    created: bool
    added_keys: list[str]
    pruned_keys: list[str]
    written: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "locale": self.locale,
            "file_path": self.file_path,
            "created": self.created,
            "added_keys": self.added_keys,
            "pruned_keys": self.pruned_keys,
            "written": self.written,
        }


@dataclass
class SyncReport:
    base_locale: str
    locales_dir: str
    fill_mode: str
    dry_run: bool
    prune_extra: bool
    files: list[FileSyncResult] = field(default_factory=list)

    @property
    def total_added(self) -> int:
        return sum(len(f.added_keys) for f in self.files)

    @property
    def total_pruned(self) -> int:
        return sum(len(f.pruned_keys) for f in self.files)

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_locale": self.base_locale,
            "locales_dir": self.locales_dir,
            "fill_mode": self.fill_mode,
            "dry_run": self.dry_run,
            "prune_extra": self.prune_extra,
            "summary": {
                "files_processed": len(self.files),
                "total_added": self.total_added,
                "total_pruned": self.total_pruned,
            },
            "files": [f.to_dict() for f in self.files],
        }


def _make_placeholder_value(base_value: Any, fill_mode: str) -> Any:
    if isinstance(base_value, dict):
        return {k: _make_placeholder_value(v, fill_mode) for k, v in base_value.items()}
    if isinstance(base_value, str):
        if fill_mode == "empty":
            return ""
        if fill_mode == "todo":
            return f"[TODO] {base_value}"
        if fill_mode == "base":
            return base_value
        raise ValueError(f"Unsupported fill_mode: {fill_mode}")
    return copy.deepcopy(base_value)


def _collect_leaf_keys(data: Any, prefix: str = "") -> list[str]:
    keys: list[str] = []
    if isinstance(data, dict):
        if not data and prefix:
            return [prefix]
        for k, v in data.items():
            full = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                keys.extend(_collect_leaf_keys(v, full))
            else:
                keys.append(full)
    elif prefix:
        keys.append(prefix)
    return keys


def _sync_json_objects(
    base_obj: dict[str, Any],
    target_obj: dict[str, Any],
    *,
    fill_mode: str,
    prune_extra: bool,
    prefix: str = "",
) -> tuple[dict[str, Any], list[str], list[str]]:
    synced: dict[str, Any] = {}
    added: list[str] = []
    pruned: list[str] = []

    for key, base_val in base_obj.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if key not in target_obj:
            synced[key] = _make_placeholder_value(base_val, fill_mode)
            if isinstance(base_val, dict):
                added.extend(_collect_leaf_keys(base_val, full_key))
            else:
                added.append(full_key)
        else:
            target_val = target_obj[key]
            if isinstance(base_val, dict) and isinstance(target_val, dict):
                child_synced, child_added, child_pruned = _sync_json_objects(
                    base_val,
                    target_val,
                    fill_mode=fill_mode,
                    prune_extra=prune_extra,
                    prefix=full_key,
                )
                synced[key] = child_synced
                added.extend(child_added)
                pruned.extend(child_pruned)
            elif isinstance(base_val, dict) and not isinstance(target_val, dict):
                synced[key] = _make_placeholder_value(base_val, fill_mode)
                added.extend(_collect_leaf_keys(base_val, full_key))
            else:
                synced[key] = copy.deepcopy(target_val)

    for key, target_val in target_obj.items():
        if key in base_obj:
            continue
        full_key = f"{prefix}.{key}" if prefix else key
        if prune_extra:
            if isinstance(target_val, dict):
                pruned.extend(_collect_leaf_keys(target_val, full_key))
            else:
                pruned.append(full_key)
        else:
            synced[key] = copy.deepcopy(target_val)

    return synced, added, pruned


def _escape_properties_value(val: str) -> str:
    return val.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _escape_po_value(val: str) -> str:
    return (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def _resolve_target_file_path(
    locales_dir: Path,
    base_locale: str,
    target_locale: str,
    base_file: Path,
) -> Path:
    base_dir = locales_dir / base_locale
    if base_dir.is_dir() and base_dir in base_file.parents:
        rel = base_file.relative_to(base_dir)
        return locales_dir / target_locale / rel

    # Flat layout: replace locale token in filename stem.
    stem = base_file.stem
    if stem == base_locale:
        new_stem = target_locale
    elif stem.endswith(f"_{base_locale}") or stem.endswith(f"-{base_locale}"):
        new_stem = f"{stem[: -len(base_locale)]}{target_locale}"
    else:
        new_stem = target_locale
    return base_file.with_name(f"{new_stem}{base_file.suffix}")


def _sync_single_json_file(
    base_file: Path,
    target_file: Path,
    locale: str,
    *,
    fill_mode: str,
    prune_extra: bool,
    dry_run: bool,
) -> FileSyncResult:
    base_data = json.loads(base_file.read_text(encoding="utf-8-sig"))
    if not isinstance(base_data, dict):
        raise ValueError(f"Base JSON file must be an object: {base_file}")

    created = not target_file.exists()
    if created:
        target_data: dict[str, Any] = {}
    else:
        loaded = json.loads(target_file.read_text(encoding="utf-8-sig"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Target JSON file must be an object: {target_file}")
        target_data = loaded

    synced, added, pruned = _sync_json_objects(
        base_data,
        target_data,
        fill_mode=fill_mode,
        prune_extra=prune_extra,
    )

    changed = created or bool(added) or bool(pruned)
    written = False
    if changed and not dry_run:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        rendered = json.dumps(synced, indent=2, ensure_ascii=False) + "\n"
        target_file.write_text(rendered, encoding="utf-8")
        written = True

    return FileSyncResult(
        locale=locale,
        file_path=str(target_file),
        created=created,
        added_keys=added,
        pruned_keys=pruned,
        written=written,
    )


def _sync_single_properties_file(
    base_file: Path,
    target_file: Path,
    locale: str,
    *,
    fill_mode: str,
    prune_extra: bool,
    dry_run: bool,
) -> FileSyncResult:
    base_entries, base_errs = parse_properties_file(base_file)
    if base_errs:
        raise ValueError(f"Cannot sync from malformed base file {base_file}: {base_errs[0][2]}")

    created = not target_file.exists()
    if created:
        target_entries = {}
    else:
        target_entries, target_errs = parse_properties_file(target_file)
        if target_errs:
            raise ValueError(
                f"Cannot sync malformed target file {target_file}: {target_errs[0][2]}"
            )

    added: list[str] = []
    pruned: list[str] = []
    lines: list[str] = []

    for key, b_entry in base_entries.items():
        if key in target_entries:
            val = str(target_entries[key].value)
        else:
            val = str(_make_placeholder_value(str(b_entry.value), fill_mode))
            added.append(key)
        lines.append(f"{key} = {_escape_properties_value(val)}")

    for key, t_entry in target_entries.items():
        if key in base_entries:
            continue
        if prune_extra:
            pruned.append(key)
        else:
            lines.append(f"{key} = {_escape_properties_value(str(t_entry.value))}")

    changed = created or bool(added) or bool(pruned)
    written = False
    if changed and not dry_run:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written = True

    return FileSyncResult(
        locale=locale,
        file_path=str(target_file),
        created=created,
        added_keys=added,
        pruned_keys=pruned,
        written=written,
    )


def _sync_single_po_file(
    base_file: Path,
    target_file: Path,
    locale: str,
    *,
    fill_mode: str,
    prune_extra: bool,
    dry_run: bool,
) -> FileSyncResult:
    base_entries, base_errs = parse_po_file(base_file, is_base=True)
    if base_errs:
        raise ValueError(f"Cannot sync from malformed base file {base_file}: {base_errs[0][2]}")

    created = not target_file.exists()
    if created:
        target_entries = {}
    else:
        target_entries, target_errs = parse_po_file(target_file, is_base=False)
        if target_errs:
            raise ValueError(
                f"Cannot sync malformed target file {target_file}: {target_errs[0][2]}"
            )

    added: list[str] = []
    pruned: list[str] = []
    blocks: list[str] = []

    for key, b_entry in base_entries.items():
        if key in target_entries:
            val = str(target_entries[key].value)
        else:
            val = str(_make_placeholder_value(str(b_entry.value), fill_mode))
            added.append(key)
        blocks.append(f'msgid "{_escape_po_value(key)}"\nmsgstr "{_escape_po_value(val)}"')

    for key, t_entry in target_entries.items():
        if key in base_entries:
            continue
        if prune_extra:
            pruned.append(key)
        else:
            val = str(t_entry.value)
            blocks.append(f'msgid "{_escape_po_value(key)}"\nmsgstr "{_escape_po_value(val)}"')

    changed = created or bool(added) or bool(pruned)
    written = False
    if changed and not dry_run:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
        written = True

    return FileSyncResult(
        locale=locale,
        file_path=str(target_file),
        created=created,
        added_keys=added,
        pruned_keys=pruned,
        written=written,
    )


def sync_skeleton(
    locales_dir: Path,
    *,
    base_locale: str = "en",
    target_locales: list[str] | None = None,
    fill_mode: str = "empty",
    prune_extra: bool = False,
    dry_run: bool = False,
) -> SyncReport:
    """Populate missing keys from base_locale into target locale files."""
    if fill_mode not in ("empty", "todo", "base"):
        raise ValueError(f"Unsupported fill mode '{fill_mode}'. Choose empty, todo, or base.")

    discovered = _discover_locale_files(locales_dir)
    if base_locale not in discovered:
        available = ", ".join(sorted(discovered)) or "(none)"
        raise ValueError(
            f"Base locale '{base_locale}' not found in {locales_dir}. "
            f"Discovered locales: {available}."
        )

    base_files = discovered[base_locale]
    if target_locales is not None:
        targets = [loc for loc in target_locales if loc != base_locale]
    else:
        targets = sorted(loc for loc in discovered if loc != base_locale)

    results: list[FileSyncResult] = []
    for locale in targets:
        for base_file in base_files:
            target_file = _resolve_target_file_path(locales_dir, base_locale, locale, base_file)
            ext = base_file.suffix.lower()
            if ext == ".json":
                res = _sync_single_json_file(
                    base_file,
                    target_file,
                    locale,
                    fill_mode=fill_mode,
                    prune_extra=prune_extra,
                    dry_run=dry_run,
                )
            elif ext == ".properties":
                res = _sync_single_properties_file(
                    base_file,
                    target_file,
                    locale,
                    fill_mode=fill_mode,
                    prune_extra=prune_extra,
                    dry_run=dry_run,
                )
            elif ext == ".po":
                res = _sync_single_po_file(
                    base_file,
                    target_file,
                    locale,
                    fill_mode=fill_mode,
                    prune_extra=prune_extra,
                    dry_run=dry_run,
                )
            else:
                continue
            results.append(res)

    return SyncReport(
        base_locale=base_locale,
        locales_dir=str(locales_dir),
        fill_mode=fill_mode,
        dry_run=dry_run,
        prune_extra=prune_extra,
        files=results,
    )
