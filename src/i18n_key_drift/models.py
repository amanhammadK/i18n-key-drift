from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    NOTE = "note"


class RuleId(str, Enum):
    PARSE_ERROR = "PARSE_ERROR"
    MISSING_KEY = "MISSING_KEY"
    EXTRA_KEY = "EXTRA_KEY"
    TYPE_MISMATCH = "TYPE_MISMATCH"
    EMPTY_TRANSLATION = "EMPTY_TRANSLATION"
    UNTRANSLATED_COPY = "UNTRANSLATED_COPY"
    PLACEHOLDER_MISMATCH = "PLACEHOLDER_MISMATCH"
    BROKEN_ICU_SYNTAX = "BROKEN_ICU_SYNTAX"
    HTML_TAG_MISMATCH = "HTML_TAG_MISMATCH"
    UNUSED_KEY = "UNUSED_KEY"


RULE_METADATA: dict[RuleId, dict[str, Any]] = {
    RuleId.PARSE_ERROR: {
        "name": "LocaleParseError",
        "short_description": "Locale file could not be parsed cleanly.",
        "default_severity": Severity.ERROR,
    },
    RuleId.MISSING_KEY: {
        "name": "MissingTranslationKey",
        "short_description": "Key exists in base locale but is missing in target locale.",
        "default_severity": Severity.ERROR,
    },
    RuleId.EXTRA_KEY: {
        "name": "ExtraTranslationKey",
        "short_description": "Key exists in target locale but not in base locale.",
        "default_severity": Severity.WARNING,
    },
    RuleId.TYPE_MISMATCH: {
        "name": "TranslationTypeMismatch",
        "short_description": "Value type in target locale differs from base locale.",
        "default_severity": Severity.ERROR,
    },
    RuleId.EMPTY_TRANSLATION: {
        "name": "EmptyTranslation",
        "short_description": "Translation string is empty or whitespace-only.",
        "default_severity": Severity.ERROR,
    },
    RuleId.UNTRANSLATED_COPY: {
        "name": "UntranslatedCopy",
        "short_description": "Target translation is identical to the base locale text.",
        "default_severity": Severity.WARNING,
    },
    RuleId.PLACEHOLDER_MISMATCH: {
        "name": "PlaceholderMismatch",
        "short_description": "Interpolation placeholders do not match base locale.",
        "default_severity": Severity.ERROR,
    },
    RuleId.BROKEN_ICU_SYNTAX: {
        "name": "BrokenIcuSyntax",
        "short_description": "Malformed ICU MessageFormat syntax or unbalanced braces.",
        "default_severity": Severity.ERROR,
    },
    RuleId.HTML_TAG_MISMATCH: {
        "name": "HtmlTagMismatch",
        "short_description": "Inline HTML tags do not match base locale or are unbalanced.",
        "default_severity": Severity.ERROR,
    },
    RuleId.UNUSED_KEY: {
        "name": "UnusedTranslationKey",
        "short_description": "Base locale key was not referenced in scanned source files.",
        "default_severity": Severity.WARNING,
    },
}


DEFAULT_SOURCE_EXTENSIONS: tuple[str, ...] = (
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".vue",
    ".svelte",
    ".html",
    ".htm",
    ".jinja",
    ".jinja2",
    ".j2",
    ".java",
    ".kt",
    ".go",
    ".rb",
    ".php",
    ".dart",
    ".swift",
    ".rs",
    ".cs",
)

DEFAULT_EXCLUDE_DIRS: tuple[str, ...] = (
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "coverage",
    "target",
)


@dataclass(frozen=True)
class LocaleEntry:
    key: str
    value: Any
    value_type: str
    file_path: str
    line: int | None = None
    namespace: str = ""
    raw_key: str = ""


@dataclass
class LocaleCatalog:
    locale: str
    files: list[str]
    file_format: str
    entries: dict[str, LocaleEntry] = field(default_factory=dict)
    parse_errors: list[tuple[str, int | None, str]] = field(default_factory=list)


@dataclass(frozen=True)
class Finding:
    rule_id: RuleId
    severity: Severity
    locale: str
    key: str
    file_path: str
    line: int | None
    message: str
    base_value: str | None = None
    target_value: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "rule_id": self.rule_id.value,
            "severity": self.severity.value,
            "locale": self.locale,
            "key": self.key,
            "file_path": self.file_path,
            "line": self.line,
            "message": self.message,
        }
        if self.base_value is not None:
            payload["base_value"] = self.base_value
        if self.target_value is not None:
            payload["target_value"] = self.target_value
        if self.details:
            payload["details"] = self.details
        return payload


@dataclass(frozen=True)
class LocaleStats:
    locale: str
    total_base_keys: int
    present_keys: int
    missing_keys: int
    extra_keys: int
    empty_translations: int
    untranslated_copies: int
    placeholder_mismatches: int
    icu_errors: int
    html_mismatches: int
    coverage_pct: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "locale": self.locale,
            "total_base_keys": self.total_base_keys,
            "present_keys": self.present_keys,
            "missing_keys": self.missing_keys,
            "extra_keys": self.extra_keys,
            "empty_translations": self.empty_translations,
            "untranslated_copies": self.untranslated_copies,
            "placeholder_mismatches": self.placeholder_mismatches,
            "icu_errors": self.icu_errors,
            "html_mismatches": self.html_mismatches,
            "coverage_pct": self.coverage_pct,
        }


@dataclass
class AuditConfig:
    locales_dir: Path
    base_locale: str = "en"
    target_locales: list[str] | None = None
    source_dir: Path | None = None
    ignore_rules: set[str] = field(default_factory=set)
    ignore_key_patterns: list[str] = field(default_factory=list)
    min_untranslated_len: int = 4
    check_untranslated: bool = True
    check_extra_keys: bool = True
    check_html_tags: bool = True
    check_icu: bool = True
    check_placeholders: bool = True
    source_extensions: tuple[str, ...] = DEFAULT_SOURCE_EXTENSIONS
    exclude_dirs: tuple[str, ...] = DEFAULT_EXCLUDE_DIRS


@dataclass
class AuditReport:
    base_locale: str
    locales_dir: str
    checked_locales: list[str]
    total_base_keys: int
    findings: list[Finding] = field(default_factory=list)
    stats: list[LocaleStats] = field(default_factory=list)
    unused_keys: list[str] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.WARNING)

    @property
    def note_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.NOTE)

    def has_failure(self, fail_on: str) -> bool:
        if fail_on == "never":
            return False
        if fail_on == "error":
            return self.error_count > 0
        if fail_on == "warning":
            return (self.error_count + self.warning_count) > 0
        raise ValueError(f"Unsupported fail_on threshold: {fail_on}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_locale": self.base_locale,
            "locales_dir": self.locales_dir,
            "checked_locales": self.checked_locales,
            "total_base_keys": self.total_base_keys,
            "summary": {
                "errors": self.error_count,
                "warnings": self.warning_count,
                "notes": self.note_count,
                "total_findings": len(self.findings),
                "unused_keys": len(self.unused_keys),
            },
            "stats": [s.to_dict() for s in self.stats],
            "unused_keys": self.unused_keys,
            "findings": [f.to_dict() for f in self.findings],
        }
