from __future__ import annotations

import json
from pathlib import Path

from i18n_key_drift.cli import main


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def test_cli_audit_table_json_sarif_and_exit_codes(tmp_path: Path, capsys) -> None:
    _write_json(tmp_path / "en.json", {"greeting": "Hello {name}", "cta": "Continue"})
    _write_json(tmp_path / "fr.json", {"greeting": "Bonjour {nom}", "cta": "Continue"})

    # Default fail-on error -> returns 1 because PLACEHOLDER_MISMATCH is an error.
    code = main(["audit", str(tmp_path), "--format", "json"])
    assert code == 1
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["summary"]["errors"] == 1
    assert payload["summary"]["warnings"] == 1

    # SARIF output written to file and validated against SARIF 2.1.0 structure.
    sarif_file = tmp_path / "report.sarif"
    code_sarif = main(
        [
            "audit",
            str(tmp_path),
            "--format",
            "sarif",
            "--fail-on",
            "never",
            "--output",
            str(sarif_file),
        ]
    )
    assert code_sarif == 0
    sarif = json.loads(sarif_file.read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    assert sarif["runs"][0]["tool"]["driver"]["name"] == "i18n-key-drift"
    results = sarif["runs"][0]["results"]
    assert len(results) == 2
    assert {r["ruleId"] for r in results} == {"PLACEHOLDER_MISMATCH", "UNTRANSLATED_COPY"}
    assert results[0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "fr.json"

    # Table output passes when only warnings remain and fail-on=error.
    _write_json(tmp_path / "fr.json", {"greeting": "Bonjour {name}", "cta": "Continue"})
    code_ok = main(["audit", str(tmp_path), "--format", "table", "--fail-on", "error"])
    assert code_ok == 0
    table_out = capsys.readouterr().out
    assert "UNTRANSLATED_COPY" in table_out

    # Fails on warning when --fail-on warning is set.
    code_warn = main(["audit", str(tmp_path), "--format", "table", "--fail-on", "warning"])
    assert code_warn == 1
    capsys.readouterr()


def test_cli_stats_and_sync_skeleton(tmp_path: Path, capsys) -> None:
    _write_json(tmp_path / "en.json", {"a": "Alpha", "b": "Beta"})
    _write_json(tmp_path / "es.json", {"a": "Alfa"})

    code_stats = main(["stats", str(tmp_path), "--format", "table"])
    assert code_stats == 0
    stats_out = capsys.readouterr().out
    assert "50.0%" in stats_out
    assert "es" in stats_out

    code_sync = main(["sync-skeleton", str(tmp_path), "--fill", "empty", "--format", "json"])
    assert code_sync == 0
    sync_payload = json.loads(capsys.readouterr().out)
    assert sync_payload["summary"]["total_added"] == 1
    es_data = json.loads((tmp_path / "es.json").read_text(encoding="utf-8"))
    assert es_data == {"a": "Alfa", "b": ""}


def test_cli_returns_exit_code_2_on_config_or_io_errors(tmp_path: Path, capsys) -> None:
    code_missing_dir = main(["audit", str(tmp_path / "does_not_exist")])
    assert code_missing_dir == 2
    assert "Error:" in capsys.readouterr().err

    _write_json(tmp_path / "en.json", {"a": "Hello"})
    code_bad_rule = main(["audit", str(tmp_path), "--ignore-rule", "NOT_A_RULE"])
    assert code_bad_rule == 2
    assert "Unknown rule" in capsys.readouterr().err
