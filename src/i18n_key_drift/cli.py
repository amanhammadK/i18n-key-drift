from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from i18n_key_drift import __version__
from i18n_key_drift.auditor import run_audit
from i18n_key_drift.formatters import (
    format_audit_json,
    format_audit_sarif,
    format_audit_table,
    format_stats_table,
    format_sync_json,
    format_sync_table,
)
from i18n_key_drift.models import AuditConfig, RuleId
from i18n_key_drift.skeleton import sync_skeleton


def _parse_csv_arg(values: list[str] | None) -> list[str] | None:
    if not values:
        return None
    parsed: list[str] = []
    for raw in values:
        for item in raw.split(","):
            cleaned = item.strip()
            if cleaned:
                parsed.append(cleaned)
    return parsed or None


def _write_output(text: str, output_path: Path | None) -> None:
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text + "\n", encoding="utf-8")
        return
    try:
        print(text)
    except UnicodeEncodeError:
        encoded = text.encode(sys.stdout.encoding or "utf-8", errors="replace")
        sys.stdout.buffer.write(encoded + b"\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="i18n-key-drift",
        description=(
            "Localization linter for JSON, PO, and properties locale files catching missing keys, "
            "ICU and placeholder mismatches, untranslated copies, HTML drift, and unused strings."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # audit subcommand
    audit_cmd = subparsers.add_parser(
        "audit",
        help="Audit target locales against a base locale and report drift findings.",
    )
    audit_cmd.add_argument(
        "locales_dir",
        type=Path,
        help="Path to the directory containing locale files or per-locale subdirectories.",
    )
    audit_cmd.add_argument(
        "--base",
        default="en",
        help="Base reference locale name (default: en).",
    )
    audit_cmd.add_argument(
        "--locales",
        action="append",
        help="Comma-separated target locales to audit (default: all non-base locales).",
    )
    audit_cmd.add_argument(
        "--format",
        choices=("table", "json", "sarif"),
        default="table",
        help="Output format (default: table).",
    )
    audit_cmd.add_argument(
        "--source-dir",
        type=Path,
        default=None,
        help="Optional source directory to scan for unused base locale keys.",
    )
    audit_cmd.add_argument(
        "--fail-on",
        choices=("error", "warning", "never"),
        default="error",
        help="Exit non-zero when findings meet or exceed this severity (default: error).",
    )
    audit_cmd.add_argument(
        "--ignore-rule",
        action="append",
        help=(
            "Rule ID(s) to suppress (comma-separated or repeatable). "
            f"Valid: {', '.join(r.value for r in RuleId)}."
        ),
    )
    audit_cmd.add_argument(
        "--ignore-key",
        action="append",
        default=[],
        help="Glob pattern for keys to exclude from audit (repeatable, e.g. 'debug.*').",
    )
    audit_cmd.add_argument(
        "--min-untranslated-len",
        type=int,
        default=4,
        help="Minimum character length to flag identical strings as untranslated (default: 4).",
    )
    audit_cmd.add_argument(
        "--no-untranslated",
        action="store_true",
        help="Disable untranslated copy detection.",
    )
    audit_cmd.add_argument(
        "--no-extra",
        action="store_true",
        help="Disable extra key detection.",
    )
    audit_cmd.add_argument(
        "--no-html",
        action="store_true",
        help="Disable HTML tag mismatch detection.",
    )
    audit_cmd.add_argument(
        "--no-icu",
        action="store_true",
        help="Disable ICU MessageFormat syntax validation.",
    )
    audit_cmd.add_argument(
        "--no-placeholders",
        action="store_true",
        help="Disable interpolation placeholder comparison.",
    )
    audit_cmd.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write formatted output to a file path instead of stdout.",
    )

    # sync-skeleton subcommand
    sync_cmd = subparsers.add_parser(
        "sync-skeleton",
        help="Populate missing keys from the base locale into target locale files.",
    )
    sync_cmd.add_argument(
        "locales_dir",
        type=Path,
        help="Path to the locales directory.",
    )
    sync_cmd.add_argument(
        "--base",
        default="en",
        help="Base reference locale name (default: en).",
    )
    sync_cmd.add_argument(
        "--locales",
        action="append",
        help=(
            "Comma-separated target locales to sync (creates missing target files when specified)."
        ),
    )
    sync_cmd.add_argument(
        "--fill",
        choices=("empty", "todo", "base"),
        default="empty",
        help="Fill strategy for missing string keys (default: empty).",
    )
    sync_cmd.add_argument(
        "--prune-extra",
        action="store_true",
        help="Remove target keys not present in the base locale.",
    )
    sync_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="Report planned changes without modifying files on disk.",
    )
    sync_cmd.add_argument(
        "--format",
        choices=("table", "json"),
        default="table",
        help="Output format (default: table).",
    )

    # stats subcommand
    stats_cmd = subparsers.add_parser(
        "stats",
        help="Display per-locale translation coverage and issue counts.",
    )
    stats_cmd.add_argument(
        "locales_dir",
        type=Path,
        help="Path to the locales directory.",
    )
    stats_cmd.add_argument(
        "--base",
        default="en",
        help="Base reference locale name (default: en).",
    )
    stats_cmd.add_argument(
        "--locales",
        action="append",
        help="Comma-separated target locales to summarize.",
    )
    stats_cmd.add_argument(
        "--format",
        choices=("table", "json"),
        default="table",
        help="Output format (default: table).",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "audit":
            ignored_rules = set(_parse_csv_arg(args.ignore_rule) or [])
            valid_rule_ids = {r.value for r in RuleId}
            unknown = sorted({r.upper() for r in ignored_rules} - valid_rule_ids)
            if unknown:
                print(
                    f"Error: Unknown rule ID(s): {', '.join(unknown)}. "
                    f"Valid rules: {', '.join(sorted(valid_rule_ids))}.",
                    file=sys.stderr,
                )
                return 2

            config = AuditConfig(
                locales_dir=args.locales_dir,
                base_locale=args.base,
                target_locales=_parse_csv_arg(args.locales),
                source_dir=args.source_dir,
                ignore_rules=ignored_rules,
                ignore_key_patterns=list(args.ignore_key or []),
                min_untranslated_len=args.min_untranslated_len,
                check_untranslated=not args.no_untranslated,
                check_extra_keys=not args.no_extra,
                check_html_tags=not args.no_html,
                check_icu=not args.no_icu,
                check_placeholders=not args.no_placeholders,
            )
            report = run_audit(config)

            if args.format == "table":
                rendered = format_audit_table(report)
            elif args.format == "json":
                rendered = format_audit_json(report)
            else:
                rendered = format_audit_sarif(report, version=__version__)

            _write_output(rendered, args.output)
            return 1 if report.has_failure(args.fail_on) else 0

        if args.command == "sync-skeleton":
            sync_report = sync_skeleton(
                args.locales_dir,
                base_locale=args.base,
                target_locales=_parse_csv_arg(args.locales),
                fill_mode=args.fill,
                prune_extra=args.prune_extra,
                dry_run=args.dry_run,
            )
            rendered = (
                format_sync_json(sync_report)
                if args.format == "json"
                else format_sync_table(sync_report)
            )
            _write_output(rendered, None)
            return 0

        if args.command == "stats":
            config = AuditConfig(
                locales_dir=args.locales_dir,
                base_locale=args.base,
                target_locales=_parse_csv_arg(args.locales),
            )
            report = run_audit(config)
            rendered = (
                format_audit_json(report) if args.format == "json" else format_stats_table(report)
            )
            _write_output(rendered, None)
            return 0

    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return 2
