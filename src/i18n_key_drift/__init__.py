from __future__ import annotations

__version__ = "0.1.0"

from i18n_key_drift.auditor import run_audit
from i18n_key_drift.formatters import (
    format_audit_json,
    format_audit_sarif,
    format_audit_table,
    format_stats_table,
    format_sync_json,
    format_sync_table,
)
from i18n_key_drift.models import (
    AuditConfig,
    AuditReport,
    Finding,
    LocaleCatalog,
    LocaleEntry,
    LocaleStats,
    RuleId,
    Severity,
)
from i18n_key_drift.parsers import (
    load_locale_catalogs,
    parse_json_file,
    parse_po_file,
    parse_properties_file,
)
from i18n_key_drift.scanner import scan_unused_keys
from i18n_key_drift.skeleton import FileSyncResult, SyncReport, sync_skeleton
from i18n_key_drift.validators import (
    compare_html_tags,
    compare_placeholders,
    extract_placeholders,
    inspect_html_tags,
    is_untranslated_copy,
    validate_icu_message,
)

__all__ = [
    "AuditConfig",
    "AuditReport",
    "FileSyncResult",
    "Finding",
    "LocaleCatalog",
    "LocaleEntry",
    "LocaleStats",
    "RuleId",
    "Severity",
    "SyncReport",
    "__version__",
    "compare_html_tags",
    "compare_placeholders",
    "extract_placeholders",
    "format_audit_json",
    "format_audit_sarif",
    "format_audit_table",
    "format_stats_table",
    "format_sync_json",
    "format_sync_table",
    "inspect_html_tags",
    "is_untranslated_copy",
    "load_locale_catalogs",
    "parse_json_file",
    "parse_po_file",
    "parse_properties_file",
    "run_audit",
    "scan_unused_keys",
    "sync_skeleton",
    "validate_icu_message",
]
