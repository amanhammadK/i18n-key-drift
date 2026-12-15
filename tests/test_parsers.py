from __future__ import annotations

import json
from pathlib import Path

from i18n_key_drift.parsers import (
    index_json_key_lines,
    load_locale_catalogs,
    parse_json_file,
    parse_po_file,
    parse_properties_file,
)


def test_parse_nested_json_and_line_numbers(tmp_path: Path) -> None:
    content = (
        "{\n"
        '  "auth": {\n'
        '    "login": {\n'
        '      "title": "Sign in",\n'
        '      "submit": "Continue"\n'
        "    }\n"
        "  },\n"
        '  "greeting": "Hello {name}"\n'
        "}\n"
    )
    en_file = tmp_path / "en.json"
    en_file.write_text(content, encoding="utf-8")

    entries, errors = parse_json_file(en_file)
    assert errors == []
    assert set(entries.keys()) == {"auth.login.title", "auth.login.submit", "greeting"}
    assert entries["auth.login.title"].value == "Sign in"
    assert entries["auth.login.title"].line == 4
    assert entries["auth.login.submit"].line == 5
    assert entries["greeting"].line == 8

    line_map = index_json_key_lines(content)
    assert line_map["auth.login.title"] == 4


def test_parse_malformed_json_reports_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "broken.json"
    bad_file.write_text('{"a": "ok",\n "b": }\n', encoding="utf-8")

    entries, errors = parse_json_file(bad_file)
    assert entries == {}
    assert len(errors) == 1
    assert errors[0][1] == 2
    assert "Invalid JSON" in errors[0][2]


def test_parse_po_file_context_multiline_and_plurals(tmp_path: Path) -> None:
    po_text = (
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n'
        "\n"
        'msgctxt "menu"\n'
        'msgid "File"\n'
        'msgstr "Fichier"\n'
        "\n"
        'msgid "Welcome "\n'
        '"back, %(user)s"\n'
        'msgstr "Bon retour, "\n'
        '"%(user)s"\n'
        "\n"
        'msgid "%d file"\n'
        'msgid_plural "%d files"\n'
        'msgstr[0] "%d fichier"\n'
        'msgstr[1] "%d fichiers"\n'
    )
    po_file = tmp_path / "fr.po"
    po_file.write_text(po_text, encoding="utf-8")

    entries, errors = parse_po_file(po_file, is_base=False)
    assert errors == []
    assert entries["menu::File"].value == "Fichier"
    assert entries["Welcome back, %(user)s"].value == "Bon retour, %(user)s"
    assert entries["%d file[0]"].value == "%d fichier"
    assert entries["%d file[1]"].value == "%d fichiers"


def test_parse_properties_file_continuations_and_unicode(tmp_path: Path) -> None:
    props_text = (
        "# Comment line\n"
        "! Another comment\n"
        "app.title = Hello \\u0041lpha\n"
        "app.long: First part \\\n"
        "  second part\n"
        "app.colon\\:key = Value with \\n newline\n"
    )
    props_file = tmp_path / "messages_en.properties"
    props_file.write_text(props_text, encoding="utf-8")

    entries, errors = parse_properties_file(props_file)
    assert errors == []
    assert entries["app.title"].value == "Hello Alpha"
    assert entries["app.title"].line == 3
    assert entries["app.long"].value == "First part second part"
    assert entries["app.long"].line == 4
    assert entries["app.colon:key"].value == "Value with \n newline"


def test_discover_nested_locale_subdirectories(tmp_path: Path) -> None:
    (tmp_path / "en").mkdir()
    (tmp_path / "ar").mkdir()
    (tmp_path / "en" / "common.json").write_text(
        json.dumps({"save": "Save changes"}), encoding="utf-8"
    )
    (tmp_path / "en" / "errors.json").write_text(
        json.dumps({"not_found": "Item not found"}), encoding="utf-8"
    )
    (tmp_path / "ar" / "common.json").write_text(
        json.dumps({"save": "حفظ التغييرات"}), encoding="utf-8"
    )
    (tmp_path / "ar" / "errors.json").write_text(
        json.dumps({"not_found": "العنصر غير موجود"}), encoding="utf-8"
    )

    catalogs = load_locale_catalogs(tmp_path, base_locale="en")
    assert set(catalogs.keys()) == {"en", "ar"}
    assert "common.save" in catalogs["en"].entries
    assert "errors.not_found" in catalogs["ar"].entries
