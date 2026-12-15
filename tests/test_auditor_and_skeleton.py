from __future__ import annotations

import json
from pathlib import Path

from i18n_key_drift.auditor import run_audit
from i18n_key_drift.models import AuditConfig, RuleId
from i18n_key_drift.skeleton import sync_skeleton


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def test_full_audit_detects_all_drift_categories(tmp_path: Path) -> None:
    locales = tmp_path / "locales"
    src = tmp_path / "src"
    locales.mkdir()
    src.mkdir()

    _write_json(
        locales / "en.json",
        {
            "nav": {
                "home": "Home page",
                "settings": "Account settings",
            },
            "welcome": "Hello {{name}}, you have {count} messages.",
            "items": "{count, plural, one {# item} other {# items}}",
            "notice": "Click <strong>here</strong> to continue.",
            "empty_check": "Required field",
            "unused_banner": "Legacy promotional banner",
            "dynamic": {
                "err_404": "Not found",
            },
        },
    )
    _write_json(
        locales / "es.json",
        {
            "nav": {
                "home": "Home page",  # UNTRANSLATED_COPY
                # nav.settings -> MISSING_KEY
                "extra_tab": "Extra",  # EXTRA_KEY
            },
            "welcome": "Hola {{nombre}}, tienes {count} mensajes.",  # PLACEHOLDER_MISMATCH
            "items": "{count, plural, one {# elemento}",  # BROKEN_ICU_SYNTAX
            "notice": "Haz clic <em>aqui</em> para continuar.",  # HTML_TAG_MISMATCH
            "empty_check": "   ",  # EMPTY_TRANSLATION
            "unused_banner": "Banner promocional antiguo",
            "dynamic": {
                "err_404": "No encontrado",
            },
        },
    )

    (src / "app.tsx").write_text(
        'const a = t("nav.home");\n'
        'const b = t("nav.settings");\n'
        'const c = t("welcome");\n'
        'const d = t("items");\n'
        'const e = t("notice");\n'
        'const f = t("empty_check");\n'
        "const g = t(`dynamic.${code}`);\n",
        encoding="utf-8",
    )

    report = run_audit(AuditConfig(locales_dir=locales, base_locale="en", source_dir=src))
    rule_ids = {f.rule_id for f in report.findings}

    assert RuleId.MISSING_KEY in rule_ids
    assert RuleId.EXTRA_KEY in rule_ids
    assert RuleId.UNTRANSLATED_COPY in rule_ids
    assert RuleId.PLACEHOLDER_MISMATCH in rule_ids
    assert RuleId.BROKEN_ICU_SYNTAX in rule_ids
    assert RuleId.HTML_TAG_MISMATCH in rule_ids
    assert RuleId.EMPTY_TRANSLATION in rule_ids
    assert RuleId.UNUSED_KEY in rule_ids

    # Dynamic prefix `dynamic.${code}` protects `dynamic.err_404`, while `unused_banner` is flagged.
    assert report.unused_keys == ["unused_banner"]
    assert len(report.stats) == 1
    assert report.stats[0].locale == "es"
    assert report.stats[0].missing_keys == 1
    assert report.stats[0].extra_keys == 1


def test_audit_detects_structural_type_mismatch(tmp_path: Path) -> None:
    _write_json(tmp_path / "en.json", {"auth": {"title": "Sign in", "subtitle": "Welcome"}})
    _write_json(tmp_path / "fr.json", {"auth": "Connexion"})

    report = run_audit(AuditConfig(locales_dir=tmp_path, base_locale="en"))
    type_findings = [f for f in report.findings if f.rule_id == RuleId.TYPE_MISMATCH]
    assert len(type_findings) == 1
    assert type_findings[0].key == "auth"


def test_audit_ignore_key_and_ignore_rule(tmp_path: Path) -> None:
    _write_json(tmp_path / "en.json", {"debug": {"flag": "Debug mode"}, "title": "Hello world"})
    _write_json(tmp_path / "de.json", {"debug": {"flag": "Debug mode"}, "title": "Hello world"})

    report = run_audit(
        AuditConfig(
            locales_dir=tmp_path,
            base_locale="en",
            ignore_key_patterns=["debug.*"],
            ignore_rules={"UNTRANSLATED_COPY"},
        )
    )
    assert report.findings == []
    assert report.total_base_keys == 1


def test_audit_po_and_properties_catalogs(tmp_path: Path) -> None:
    po_dir = tmp_path / "po"
    po_dir.mkdir()
    (po_dir / "en.po").write_text(
        'msgid "Hello %(user)s"\nmsgstr ""\n\nmsgid "Logout"\nmsgstr ""\n',
        encoding="utf-8",
    )
    (po_dir / "fr.po").write_text(
        'msgid "Hello %(user)s"\nmsgstr "Bonjour %(nom)s"\n\nmsgid "Logout"\nmsgstr ""\n',
        encoding="utf-8",
    )

    po_report = run_audit(AuditConfig(locales_dir=po_dir, base_locale="en"))
    po_rules = {f.rule_id for f in po_report.findings}
    assert RuleId.PLACEHOLDER_MISMATCH in po_rules
    assert RuleId.EMPTY_TRANSLATION in po_rules

    props_dir = tmp_path / "props"
    props_dir.mkdir()
    (props_dir / "messages_en.properties").write_text(
        "welcome = Welcome {name}\nclose = Close window\n",
        encoding="utf-8",
    )
    (props_dir / "messages_es.properties").write_text(
        "welcome = Bienvenido {name}\n",
        encoding="utf-8",
    )

    props_report = run_audit(AuditConfig(locales_dir=props_dir, base_locale="en"))
    assert len(props_report.findings) == 1
    assert props_report.findings[0].rule_id == RuleId.MISSING_KEY
    assert props_report.findings[0].key == "close"


def test_sync_skeleton_json_dry_run_apply_and_prune(tmp_path: Path) -> None:
    _write_json(
        tmp_path / "en.json",
        {
            "auth": {"login": "Sign in", "logout": "Sign out"},
            "common": {"save": "Save"},
        },
    )
    _write_json(
        tmp_path / "es.json",
        {
            "auth": {"login": "Iniciar sesion"},
            "obsolete": "Old string",
        },
    )

    dry = sync_skeleton(
        tmp_path,
        base_locale="en",
        fill_mode="todo",
        prune_extra=True,
        dry_run=True,
    )
    assert dry.total_added == 2
    assert dry.total_pruned == 1
    assert not dry.files[0].written
    # Verify disk unchanged on dry run
    es_before = json.loads((tmp_path / "es.json").read_text(encoding="utf-8"))
    assert "obsolete" in es_before

    applied = sync_skeleton(
        tmp_path,
        base_locale="en",
        target_locales=["es", "de"],
        fill_mode="todo",
        prune_extra=True,
        dry_run=False,
    )
    assert len(applied.files) == 2
    es_after = json.loads((tmp_path / "es.json").read_text(encoding="utf-8"))
    assert es_after == {
        "auth": {"login": "Iniciar sesion", "logout": "[TODO] Sign out"},
        "common": {"save": "[TODO] Save"},
    }
    de_after = json.loads((tmp_path / "de.json").read_text(encoding="utf-8"))
    assert de_after == {
        "auth": {"login": "[TODO] Sign in", "logout": "[TODO] Sign out"},
        "common": {"save": "[TODO] Save"},
    }


def test_sync_skeleton_properties_and_po(tmp_path: Path) -> None:
    props_dir = tmp_path / "props"
    props_dir.mkdir()
    (props_dir / "messages_en.properties").write_text(
        "k1 = First\nk2 = Second\n",
        encoding="utf-8",
    )
    (props_dir / "messages_fr.properties").write_text(
        "k1 = Premier\n",
        encoding="utf-8",
    )
    res_props = sync_skeleton(props_dir, base_locale="en", fill_mode="empty")
    assert res_props.total_added == 1
    updated_props = (props_dir / "messages_fr.properties").read_text(encoding="utf-8")
    assert "k1 = Premier" in updated_props
    assert "k2 =" in updated_props

    po_dir = tmp_path / "po"
    po_dir.mkdir()
    (po_dir / "en.po").write_text('msgid "Save"\nmsgstr "Save"\n', encoding="utf-8")
    res_po = sync_skeleton(po_dir, base_locale="en", target_locales=["ar"], fill_mode="empty")
    assert res_po.total_added == 1
    assert (po_dir / "ar.po").exists()
    assert 'msgid "Save"' in (po_dir / "ar.po").read_text(encoding="utf-8")
