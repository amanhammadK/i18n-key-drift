from __future__ import annotations

import fnmatch
from pathlib import Path

from i18n_key_drift.models import (
    AuditConfig,
    AuditReport,
    Finding,
    LocaleCatalog,
    LocaleStats,
    RuleId,
    Severity,
)
from i18n_key_drift.parsers import load_locale_catalogs
from i18n_key_drift.scanner import scan_unused_keys
from i18n_key_drift.validators import (
    compare_html_tags,
    compare_placeholders,
    is_untranslated_copy,
    validate_icu_message,
)


def _is_key_ignored(key: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(key, pat) for pat in patterns)


def _is_rule_ignored(rule_id: RuleId, ignored_rules: set[str]) -> bool:
    return rule_id.value.upper() in ignored_rules


def _build_prefix_set(keys: set[str]) -> set[str]:
    """Return all proper dot-delimited ancestor prefixes for keys."""
    prefixes: set[str] = set()
    for key in keys:
        parts = key.split(".")
        for idx in range(1, len(parts)):
            prefixes.add(".".join(parts[:idx]))
    return prefixes


def _audit_target_locale(
    base: LocaleCatalog,
    target: LocaleCatalog,
    config: AuditConfig,
    ignored_rules: set[str],
) -> tuple[list[Finding], LocaleStats]:
    findings: list[Finding] = []
    default_target_file = target.files[0] if target.files else str(config.locales_dir)

    for file_path, line, message in target.parse_errors:
        if not _is_rule_ignored(RuleId.PARSE_ERROR, ignored_rules):
            findings.append(
                Finding(
                    rule_id=RuleId.PARSE_ERROR,
                    severity=Severity.ERROR,
                    locale=target.locale,
                    key="<file>",
                    file_path=file_path,
                    line=line,
                    message=message,
                )
            )

    base_keys = {k for k in base.entries if not _is_key_ignored(k, config.ignore_key_patterns)}
    target_keys = {k for k in target.entries if not _is_key_ignored(k, config.ignore_key_patterns)}

    base_prefixes = _build_prefix_set(base_keys)
    target_prefixes = _build_prefix_set(target_keys)

    structural_mismatch_target_keys: set[str] = set()
    structural_mismatch_base_keys: set[str] = set()

    # Case 1: target has leaf key `a`, base has nested keys `a.*`
    for t_key in sorted(target_keys & base_prefixes):
        structural_mismatch_target_keys.add(t_key)
        t_entry = target.entries[t_key]
        if not _is_rule_ignored(RuleId.TYPE_MISMATCH, ignored_rules):
            findings.append(
                Finding(
                    rule_id=RuleId.TYPE_MISMATCH,
                    severity=Severity.ERROR,
                    locale=target.locale,
                    key=t_key,
                    file_path=t_entry.file_path,
                    line=t_entry.line,
                    message=(
                        f"Expected nested object matching base locale, found {t_entry.value_type}."
                    ),
                    target_value=str(t_entry.value),
                )
            )

    # Case 2: base has leaf key `a`, target has nested keys `a.*`
    for b_key in sorted(base_keys & target_prefixes):
        structural_mismatch_base_keys.add(b_key)
        b_entry = base.entries[b_key]
        if not _is_rule_ignored(RuleId.TYPE_MISMATCH, ignored_rules):
            findings.append(
                Finding(
                    rule_id=RuleId.TYPE_MISMATCH,
                    severity=Severity.ERROR,
                    locale=target.locale,
                    key=b_key,
                    file_path=default_target_file,
                    line=None,
                    message=(
                        f"Expected {b_entry.value_type} matching base locale, found nested object."
                    ),
                    base_value=str(b_entry.value),
                )
            )

    missing_count = 0
    extra_count = 0
    empty_count = 0
    untranslated_count = 0
    placeholder_count = 0
    icu_count = 0
    html_count = 0
    present_non_empty = 0

    for key in sorted(base_keys):
        b_entry = base.entries[key]

        if key in structural_mismatch_base_keys:
            missing_count += 1
            continue

        # If target has a scalar blocking an ancestor of `key`, count as missing without spamming
        # extra MISSING_KEY if parent was already flagged as TYPE_MISMATCH, or still report missing.
        if key not in target_keys:
            missing_count += 1
            if not _is_rule_ignored(RuleId.MISSING_KEY, ignored_rules):
                findings.append(
                    Finding(
                        rule_id=RuleId.MISSING_KEY,
                        severity=Severity.ERROR,
                        locale=target.locale,
                        key=key,
                        file_path=default_target_file,
                        line=None,
                        message=f"Missing translation key '{key}' (defined in '{base.locale}').",
                        base_value=str(b_entry.value) if b_entry.value is not None else None,
                    )
                )
            continue

        t_entry = target.entries[key]

        if b_entry.value_type != t_entry.value_type:
            if not _is_rule_ignored(RuleId.TYPE_MISMATCH, ignored_rules):
                findings.append(
                    Finding(
                        rule_id=RuleId.TYPE_MISMATCH,
                        severity=Severity.ERROR,
                        locale=target.locale,
                        key=key,
                        file_path=t_entry.file_path,
                        line=t_entry.line,
                        message=(
                            f"Type mismatch for '{key}': base is {b_entry.value_type}, "
                            f"target is {t_entry.value_type}."
                        ),
                        base_value=str(b_entry.value),
                        target_value=str(t_entry.value),
                    )
                )
            continue

        if b_entry.value_type != "str":
            present_non_empty += 1
            continue

        base_str = str(b_entry.value)
        target_str = str(t_entry.value)

        if base_str.strip() and not target_str.strip():
            empty_count += 1
            if not _is_rule_ignored(RuleId.EMPTY_TRANSLATION, ignored_rules):
                findings.append(
                    Finding(
                        rule_id=RuleId.EMPTY_TRANSLATION,
                        severity=Severity.ERROR,
                        locale=target.locale,
                        key=key,
                        file_path=t_entry.file_path,
                        line=t_entry.line,
                        message=f"Empty translation for key '{key}'.",
                        base_value=base_str,
                        target_value=target_str,
                    )
                )
            continue

        present_non_empty += 1

        target_icu_valid = True
        if config.check_icu:
            icu_result = validate_icu_message(target_str)
            if not icu_result.valid:
                target_icu_valid = False
                icu_count += 1
                if not _is_rule_ignored(RuleId.BROKEN_ICU_SYNTAX, ignored_rules):
                    findings.append(
                        Finding(
                            rule_id=RuleId.BROKEN_ICU_SYNTAX,
                            severity=Severity.ERROR,
                            locale=target.locale,
                            key=key,
                            file_path=t_entry.file_path,
                            line=t_entry.line,
                            message=f"Broken ICU syntax in '{key}': {'; '.join(icu_result.errors)}",
                            base_value=base_str,
                            target_value=target_str,
                            details={"icu_errors": list(icu_result.errors)},
                        )
                    )

        if config.check_placeholders and target_icu_valid:
            missing_ph, extra_ph = compare_placeholders(base_str, target_str)
            if missing_ph or extra_ph:
                placeholder_count += 1
                if not _is_rule_ignored(RuleId.PLACEHOLDER_MISMATCH, ignored_rules):
                    parts: list[str] = []
                    if missing_ph:
                        parts.append(f"missing {', '.join(missing_ph)}")
                    if extra_ph:
                        parts.append(f"extra {', '.join(extra_ph)}")
                    findings.append(
                        Finding(
                            rule_id=RuleId.PLACEHOLDER_MISMATCH,
                            severity=Severity.ERROR,
                            locale=target.locale,
                            key=key,
                            file_path=t_entry.file_path,
                            line=t_entry.line,
                            message=f"Placeholder mismatch in '{key}': {'; '.join(parts)}.",
                            base_value=base_str,
                            target_value=target_str,
                            details={
                                "missing_placeholders": missing_ph,
                                "extra_placeholders": extra_ph,
                            },
                        )
                    )

        if config.check_html_tags:
            html_issues = compare_html_tags(base_str, target_str)
            if html_issues:
                html_count += 1
                if not _is_rule_ignored(RuleId.HTML_TAG_MISMATCH, ignored_rules):
                    findings.append(
                        Finding(
                            rule_id=RuleId.HTML_TAG_MISMATCH,
                            severity=Severity.ERROR,
                            locale=target.locale,
                            key=key,
                            file_path=t_entry.file_path,
                            line=t_entry.line,
                            message=f"HTML tag mismatch in '{key}': {' '.join(html_issues)}",
                            base_value=base_str,
                            target_value=target_str,
                            details={"html_issues": html_issues},
                        )
                    )

        if config.check_untranslated and is_untranslated_copy(
            base_str,
            target_str,
            min_length=config.min_untranslated_len,
        ):
            untranslated_count += 1
            if not _is_rule_ignored(RuleId.UNTRANSLATED_COPY, ignored_rules):
                findings.append(
                    Finding(
                        rule_id=RuleId.UNTRANSLATED_COPY,
                        severity=Severity.WARNING,
                        locale=target.locale,
                        key=key,
                        file_path=t_entry.file_path,
                        line=t_entry.line,
                        message=(
                            f"Untranslated copy in '{key}': value is identical to '{base.locale}'."
                        ),
                        base_value=base_str,
                        target_value=target_str,
                    )
                )

    if config.check_extra_keys:
        for t_key in sorted(target_keys - base_keys):
            if t_key in structural_mismatch_target_keys:
                continue
            # Skip children of a structural mismatch already reported on base key
            if any(t_key.startswith(f"{bk}.") for bk in structural_mismatch_base_keys):
                continue
            extra_count += 1
            t_entry = target.entries[t_key]
            if not _is_rule_ignored(RuleId.EXTRA_KEY, ignored_rules):
                findings.append(
                    Finding(
                        rule_id=RuleId.EXTRA_KEY,
                        severity=Severity.WARNING,
                        locale=target.locale,
                        key=t_key,
                        file_path=t_entry.file_path,
                        line=t_entry.line,
                        message=f"Extra key '{t_key}' not present in base locale '{base.locale}'.",
                        target_value=str(t_entry.value) if t_entry.value is not None else None,
                    )
                )

    total_base = len(base_keys)
    coverage = round((present_non_empty / total_base) * 100.0, 1) if total_base else 100.0

    stats = LocaleStats(
        locale=target.locale,
        total_base_keys=total_base,
        present_keys=present_non_empty,
        missing_keys=missing_count,
        extra_keys=extra_count,
        empty_translations=empty_count,
        untranslated_copies=untranslated_count,
        placeholder_mismatches=placeholder_count,
        icu_errors=icu_count,
        html_mismatches=html_count,
        coverage_pct=coverage,
    )
    return findings, stats


def run_audit(config: AuditConfig) -> AuditReport:
    """Execute a full localization drift audit according to config."""
    locales_dir = Path(config.locales_dir)
    catalogs = load_locale_catalogs(locales_dir, base_locale=config.base_locale)

    if config.base_locale not in catalogs:
        available = ", ".join(sorted(catalogs)) or "(none)"
        raise ValueError(
            f"Base locale '{config.base_locale}' not found in {locales_dir}. "
            f"Discovered locales: {available}."
        )

    ignored_rules = {r.strip().upper() for r in config.ignore_rules}
    base = catalogs[config.base_locale]

    if config.target_locales is not None:
        missing_targets = [loc for loc in config.target_locales if loc not in catalogs]
        if missing_targets:
            available = ", ".join(sorted(catalogs))
            raise ValueError(
                f"Requested target locale(s) not found: {', '.join(missing_targets)}. "
                f"Discovered locales: {available}."
            )
        target_names = [loc for loc in config.target_locales if loc != config.base_locale]
    else:
        target_names = sorted(loc for loc in catalogs if loc != config.base_locale)

    findings: list[Finding] = []

    # Check parse errors and broken ICU syntax in base locale.
    for file_path, line, message in base.parse_errors:
        if not _is_rule_ignored(RuleId.PARSE_ERROR, ignored_rules):
            findings.append(
                Finding(
                    rule_id=RuleId.PARSE_ERROR,
                    severity=Severity.ERROR,
                    locale=base.locale,
                    key="<file>",
                    file_path=file_path,
                    line=line,
                    message=message,
                )
            )

    filtered_base_keys = {
        k for k in base.entries if not _is_key_ignored(k, config.ignore_key_patterns)
    }

    if config.check_icu and not _is_rule_ignored(RuleId.BROKEN_ICU_SYNTAX, ignored_rules):
        for key in sorted(filtered_base_keys):
            entry = base.entries[key]
            if entry.value_type != "str":
                continue
            icu_res = validate_icu_message(str(entry.value))
            if not icu_res.valid:
                findings.append(
                    Finding(
                        rule_id=RuleId.BROKEN_ICU_SYNTAX,
                        severity=Severity.ERROR,
                        locale=base.locale,
                        key=key,
                        file_path=entry.file_path,
                        line=entry.line,
                        message=(
                            f"Broken ICU syntax in base locale key '{key}': "
                            f"{'; '.join(icu_res.errors)}"
                        ),
                        base_value=str(entry.value),
                        details={"icu_errors": list(icu_res.errors)},
                    )
                )

    stats: list[LocaleStats] = []
    for locale in target_names:
        loc_findings, loc_stats = _audit_target_locale(
            base=base,
            target=catalogs[locale],
            config=config,
            ignored_rules=ignored_rules,
        )
        findings.extend(loc_findings)
        stats.append(loc_stats)

    unused_keys: list[str] = []
    if config.source_dir is not None:
        unused_keys = scan_unused_keys(
            filtered_base_keys,
            Path(config.source_dir),
            extensions=config.source_extensions,
            exclude_dirs=config.exclude_dirs,
        )
        if not _is_rule_ignored(RuleId.UNUSED_KEY, ignored_rules):
            for key in unused_keys:
                entry = base.entries[key]
                findings.append(
                    Finding(
                        rule_id=RuleId.UNUSED_KEY,
                        severity=Severity.WARNING,
                        locale=base.locale,
                        key=key,
                        file_path=entry.file_path,
                        line=entry.line,
                        message=(
                            f"Base locale key '{key}' was not referenced in {config.source_dir}."
                        ),
                        base_value=str(entry.value) if entry.value is not None else None,
                    )
                )

    return AuditReport(
        base_locale=config.base_locale,
        locales_dir=str(locales_dir),
        checked_locales=target_names,
        total_base_keys=len(filtered_base_keys),
        findings=findings,
        stats=stats,
        unused_keys=unused_keys,
    )
