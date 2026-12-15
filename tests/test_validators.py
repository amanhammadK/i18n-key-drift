from __future__ import annotations

from i18n_key_drift.validators import (
    compare_html_tags,
    compare_placeholders,
    extract_placeholders,
    is_untranslated_copy,
    validate_icu_message,
)


def test_validate_icu_valid_plural_select_and_escaped_braces() -> None:
    msg = (
        "{gender, select, "
        "female {{count, plural, offset:1 "
        "=0 {She has none} one {She has # item} other {She has # items}}} "
        "other {{count, plural, "
        "=0 {They have none} one {They have # item} other {They have # items}}}"
        "}"
    )
    res = validate_icu_message(msg)
    assert res.valid
    assert res.errors == ()
    assert res.variables == frozenset({"gender", "count"})

    escaped = "Use '{literal}' braces and ''quotes'' for {name}"
    res_esc = validate_icu_message(escaped)
    assert res_esc.valid
    assert res_esc.variables == frozenset({"name"})


def test_validate_icu_catches_broken_syntax() -> None:
    unclosed = "{count, plural, one {# file} other {# files}"
    res1 = validate_icu_message(unclosed)
    assert not res1.valid
    assert any("Unclosed" in e for e in res1.errors)

    missing_other = "{count, plural, one {# file} few {# files}}"
    res2 = validate_icu_message(missing_other)
    assert not res2.valid
    assert any("missing required 'other'" in e for e in res2.errors)

    bad_selector = "{count, plural, single {# file} other {# files}}"
    res3 = validate_icu_message(bad_selector)
    assert not res3.valid
    assert any("Invalid plural selector 'single'" in e for e in res3.errors)

    extra_brace = "Hello {name}}!"
    res4 = validate_icu_message(extra_brace)
    assert not res4.valid
    assert any("Unexpected closing '}'" in e for e in res4.errors)


def test_extract_and_compare_all_placeholder_styles() -> None:
    base = "Hello {{name}}, {count} items for %(user)s (%s, %d) and ${env}"
    target_ok = "Hola {{name}}, {count} elementos para %(user)s (%s, %d) en ${env}"
    target_bad = "Hola {{nombre}}, {count} elementos para %(usuario)s (%s) en ${env}"

    ph = extract_placeholders(base)
    assert "{{name}}" in ph
    assert "{count}" in ph
    assert "%(user)s" in ph
    assert "%s" in ph
    assert "%d" in ph
    assert "${env}" in ph

    assert compare_placeholders(base, target_ok) == ([], [])

    missing, extra = compare_placeholders(base, target_bad)
    assert "{{name}}" in missing
    assert "%(user)s" in missing
    assert "%d" in missing
    assert "{{nombre}}" in extra
    assert "%(usuario)s" in extra


def test_compare_html_tags_allows_reordering_and_catches_drift() -> None:
    base = 'Read our <a href="/terms"><strong>Terms</strong></a><br/>today.'
    target_ok = 'Lea hoy nuestros <a href="/terminos"><strong>Terminos</strong></a><br>.'
    assert compare_html_tags(base, target_ok) == []

    target_missing_strong = 'Lea hoy nuestros <a href="/terminos">Terminos</a><br>.'
    issues_missing = compare_html_tags(base, target_missing_strong)
    assert any("Missing HTML tags" in msg and "<strong>" in msg for msg in issues_missing)

    target_unbalanced = 'Lea <a href="/terminos"><strong>Terminos</a></strong><br>.'
    issues_unbal = compare_html_tags(base, target_unbalanced)
    assert any("Mismatched closing tag" in msg for msg in issues_unbal)

    # Plain math inequality must not be treated as HTML tags.
    assert compare_html_tags("Value must be < 10 and > 0", "El valor debe ser < 10 y > 0") == []


def test_untranslated_copy_heuristics() -> None:
    assert is_untranslated_copy("Save changes", "Save changes")
    assert is_untranslated_copy("Hello {name}", "Hello {name}")
    assert not is_untranslated_copy("Save changes", "Guardar cambios")
    assert not is_untranslated_copy("{count}", "{count}")
    assert not is_untranslated_copy("https://example.com", "https://example.com")
    assert not is_untranslated_copy("JSON", "JSON")
    assert not is_untranslated_copy("OK", "OK", min_length=4)
