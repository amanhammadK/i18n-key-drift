from __future__ import annotations

import json
from pathlib import Path

import pytest

from i18n_key_drift.auditor import run_audit
from i18n_key_drift.models import AuditConfig, RuleId
from i18n_key_drift.parsers import parse_po_file
from i18n_key_drift.skeleton import sync_skeleton
from i18n_key_drift.validators import validate_icu_message


def test_icu_select_missing_other_and_unknown_format() -> None:
    res_missing = validate_icu_message("{role, select, admin {Admin} user {User}}")
    assert not res_missing.valid
    assert any("missing required 'other'" in err for err in res_missing.errors)

    res_unknown = validate_icu_message("{amount, currency, USD}")
    assert not res_unknown.valid
    assert any("Unknown ICU format type" in err for err in res_unknown.errors)


def test_base_locale_broken_icu_is_flagged(tmp_path: Path) -> None:
    (tmp_path / "en.json").write_text(
        json.dumps({"broken": "{count, plural, one {# item}"}),
        encoding="utf-8",
    )
    (tmp_path / "es.json").write_text(
        json.dumps({"broken": "{count, plural, one {# elemento} other {# elementos}}"}),
        encoding="utf-8",
    )
    report = run_audit(AuditConfig(locales_dir=tmp_path, base_locale="en"))
    base_icu = [
        f for f in report.findings if f.locale == "en" and f.rule_id == RuleId.BROKEN_ICU_SYNTAX
    ]
    assert len(base_icu) == 1
    assert base_icu[0].key == "broken"


def test_utf8_bom_and_rtl_arabic_audit(tmp_path: Path) -> None:
    (tmp_path / "en.json").write_text(
        json.dumps({"title": "Welcome {name}", "action": "Confirm"}),
        encoding="utf-8-sig",
    )
    (tmp_path / "ar.json").write_text(
        json.dumps({"title": "مرحبا {name}", "action": "تأكيد"}, ensure_ascii=False),
        encoding="utf-8-sig",
    )
    report = run_audit(AuditConfig(locales_dir=tmp_path, base_locale="en"))
    assert report.findings == []
    assert report.stats[0].coverage_pct == 100.0


def test_malformed_po_directive_reported(tmp_path: Path) -> None:
    bad_po = tmp_path / "es.po"
    bad_po.write_text('msgid "Hello"\nBOGUS_DIRECTIVE "Hola"\n', encoding="utf-8")
    _, errors = parse_po_file(bad_po)
    assert len(errors) == 1
    assert errors[0][1] == 2


def test_sync_skeleton_nested_locale_subdirectories(tmp_path: Path) -> None:
    (tmp_path / "en").mkdir()
    (tmp_path / "fr").mkdir()
    (tmp_path / "en" / "common.json").write_text(
        json.dumps({"ok": "OK", "cancel": "Cancel"}),
        encoding="utf-8",
    )
    (tmp_path / "fr" / "common.json").write_text(
        json.dumps({"ok": "OK"}),
        encoding="utf-8",
    )

    result = sync_skeleton(tmp_path, base_locale="en", fill_mode="base")
    assert result.total_added == 1
    updated = json.loads((tmp_path / "fr" / "common.json").read_text(encoding="utf-8"))
    assert updated == {"ok": "OK", "cancel": "Cancel"}


def test_audit_missing_base_locale_raises_value_error(tmp_path: Path) -> None:
    (tmp_path / "es.json").write_text(json.dumps({"a": "Hola"}), encoding="utf-8")
    with pytest.raises(ValueError, match="Base locale 'en' not found"):
        run_audit(AuditConfig(locales_dir=tmp_path, base_locale="en"))
