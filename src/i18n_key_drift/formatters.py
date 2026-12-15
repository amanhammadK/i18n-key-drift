from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from i18n_key_drift.models import RULE_METADATA, AuditReport, RuleId, Severity
from i18n_key_drift.skeleton import SyncReport

SARIF_SCHEMA_URL = "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json"


def _render_ascii_table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def fmt_row(cells: list[str]) -> str:
        return " | ".join(cell.ljust(widths[idx]) for idx, cell in enumerate(cells))

    sep = "-+-".join("-" * w for w in widths)
    lines = [fmt_row(headers), sep]
    lines.extend(fmt_row(row) for row in rows)
    return "\n".join(lines)


def _display_path(file_path: str, base_dir: str) -> str:
    try:
        rel = Path(file_path).relative_to(Path(base_dir))
        return rel.as_posix()
    except ValueError:
        return Path(file_path).as_posix()


def format_stats_table(report: AuditReport) -> str:
    lines: list[str] = [
        f"Base locale: {report.base_locale} ({report.total_base_keys} keys)",
        f"Locales dir: {report.locales_dir}",
        "",
    ]
    if not report.stats:
        lines.append("No target locales found to compare against base locale.")
        return "\n".join(lines)

    headers = [
        "LOCALE",
        "COVERAGE",
        "PRESENT",
        "MISSING",
        "EXTRA",
        "EMPTY",
        "UNTRANSLATED",
        "PLACEHOLDER",
        "ICU",
        "HTML",
    ]
    rows = [
        [
            s.locale,
            f"{s.coverage_pct:.1f}%",
            f"{s.present_keys}/{s.total_base_keys}",
            str(s.missing_keys),
            str(s.extra_keys),
            str(s.empty_translations),
            str(s.untranslated_copies),
            str(s.placeholder_mismatches),
            str(s.icu_errors),
            str(s.html_mismatches),
        ]
        for s in report.stats
    ]
    lines.append(_render_ascii_table(headers, rows))
    return "\n".join(lines)


def format_audit_table(report: AuditReport) -> str:
    sections: list[str] = [format_stats_table(report), ""]

    if not report.findings:
        sections.append("No localization drift findings detected.")
        return "\n".join(sections)

    headers = ["SEVERITY", "RULE", "LOCALE", "LOCATION", "KEY", "MESSAGE"]
    rows: list[list[str]] = []
    for finding in report.findings:
        loc = _display_path(finding.file_path, report.locales_dir)
        if finding.line is not None:
            loc = f"{loc}:{finding.line}"
        rows.append(
            [
                finding.severity.value.upper(),
                finding.rule_id.value,
                finding.locale,
                loc,
                finding.key,
                finding.message,
            ]
        )

    sections.append(_render_ascii_table(headers, rows))
    sections.append("")
    sections.append(
        f"Summary: {report.error_count} error(s), "
        f"{report.warning_count} warning(s), "
        f"{report.note_count} note(s)"
    )
    return "\n".join(sections)


def format_audit_json(report: AuditReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def _sarif_level(severity: Severity) -> str:
    if severity == Severity.ERROR:
        return "error"
    if severity == Severity.WARNING:
        return "warning"
    return "note"


def format_audit_sarif(report: AuditReport, *, version: str = "0.1.0") -> str:
    rules: list[dict[str, Any]] = []
    for rule_id in RuleId:
        meta = RULE_METADATA[rule_id]
        rules.append(
            {
                "id": rule_id.value,
                "name": meta["name"],
                "shortDescription": {"text": meta["short_description"]},
                "defaultConfiguration": {"level": _sarif_level(meta["default_severity"])},
            }
        )

    results: list[dict[str, Any]] = []
    for finding in report.findings:
        uri = _display_path(finding.file_path, report.locales_dir)
        physical_location: dict[str, Any] = {
            "artifactLocation": {"uri": uri},
        }
        if finding.line is not None and finding.line >= 1:
            physical_location["region"] = {"startLine": finding.line}

        result_entry: dict[str, Any] = {
            "ruleId": finding.rule_id.value,
            "level": _sarif_level(finding.severity),
            "message": {"text": finding.message},
            "locations": [{"physicalLocation": physical_location}],
            "properties": {
                "locale": finding.locale,
                "key": finding.key,
            },
        }
        results.append(result_entry)

    sarif_doc: dict[str, Any] = {
        "$schema": SARIF_SCHEMA_URL,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "i18n-key-drift",
                        "version": version,
                        "informationUri": "https://github.com/amanhammadK/i18n-key-drift",
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif_doc, indent=2, ensure_ascii=False)


def format_sync_table(report: SyncReport) -> str:
    mode_tag = "DRY RUN" if report.dry_run else "APPLIED"
    lines = [
        f"Sync Skeleton ({mode_tag}) - base={report.base_locale}, fill={report.fill_mode}",
        "",
    ]
    if not report.files:
        lines.append("No target locale files processed.")
        return "\n".join(lines)

    headers = ["LOCALE", "FILE", "STATUS", "ADDED", "PRUNED"]
    rows: list[list[str]] = []
    for item in report.files:
        rel = _display_path(item.file_path, report.locales_dir)
        if item.created:
            status = "create" if report.dry_run else "created"
        elif item.added_keys or item.pruned_keys:
            status = "update" if report.dry_run else "updated"
        else:
            status = "up-to-date"
        rows.append(
            [
                item.locale,
                rel,
                status,
                str(len(item.added_keys)),
                str(len(item.pruned_keys)),
            ]
        )

    lines.append(_render_ascii_table(headers, rows))
    lines.append("")
    lines.append(
        f"Summary: {len(report.files)} file(s), "
        f"{report.total_added} key(s) added, "
        f"{report.total_pruned} key(s) pruned"
    )
    return "\n".join(lines)


def format_sync_json(report: SyncReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
