# i18n-key-drift

Localization linter for JSON, GNU gettext (`.po`), and Java `.properties` locale files. Audits target catalogs against a base reference locale to catch missing or extra keys, placeholder mismatches, broken ICU MessageFormat syntax, empty translations, untranslated copies, inline HTML tag drift, and unused keys across source code.

Zero third-party runtime dependencies (Python 3.10+ standard library only).

## Architecture

```
                  +-----------------------------+
                  |  locales/ (JSON/PO/props)   |
                  +--------------+--------------+
                                 |
                                 v
                  +--------------+--------------+
                  |   parsers.py (Catalogs +    |
                  |   line-number indexing)     |
                  +--------------+--------------+
                                 |
        +------------------------+------------------------+
        |                        |                        |
        v                        v                        v
+-------+--------+      +--------+--------+      +--------+--------+
|  auditor.py    |      |   scanner.py    |      |   skeleton.py   |
|  - key diff    |<-----+  unused-key     |      |  sync-skeleton  |
|  - ICU parser  |      |  source walk    |      |  empty/todo/base|
|  - placeholders|      +-----------------+      +--------+--------+
|  - HTML tags   |                                        |
|  - untranslated|                                        v
+-------+--------+                               Updated locale files
        |
        v
+-------+-----------------------------------+
|  formatters.py: table | json | sarif 2.1  |
+-------------------------------------------+
```

## Installation

Install directly from GitHub:

```bash
pip install git+https://github.com/amanhammadK/i18n-key-drift.git
```

Or install in editable mode for local development:

```bash
git clone https://github.com/amanhammadK/i18n-key-drift.git
cd i18n-key-drift
pip install -e ".[dev]"
```

## Supported Locale Layouts and Formats

- **Flat directory**: `locales/en.json`, `locales/es.json`, `locales/fr.json`, `locales/ar.json` (also `en.po`, `messages_en.properties`).
- **Per-locale subdirectories**: `locales/en/common.json`, `locales/es/common.json`, or `locales/en/LC_MESSAGES/messages.po`. Multiple files per locale are automatically namespaced by relative file stem.

## Checks Performed

| Rule ID | Severity | Description |
| --- | --- | --- |
| `PARSE_ERROR` | error | Malformed JSON, PO, or properties file. |
| `MISSING_KEY` | error | Key exists in base locale but is missing in target locale. |
| `EXTRA_KEY` | warning | Key exists in target locale but not in base locale. |
| `TYPE_MISMATCH` | error | Target value type or object nesting disagrees with base locale. |
| `EMPTY_TRANSLATION` | error | Target translation is empty or whitespace-only when base is non-empty. |
| `UNTRANSLATED_COPY` | warning | Target translation matches base prose verbatim (ignores short codes, URLs, and placeholder-only values). |
| `PLACEHOLDER_MISMATCH` | error | Mismatched `{count}`, `{{name}}`, `${var}`, `%s`, `%d`, `%1$s`, or `%(user)s` tokens. |
| `BROKEN_ICU_SYNTAX` | error | Unbalanced braces, invalid ICU format type, invalid plural selector, or missing `other` branch. |
| `HTML_TAG_MISMATCH` | error | Missing, extra, or unbalanced inline HTML tags (allows translated attributes and word-order changes). |
| `UNUSED_KEY` | warning | Base locale key not referenced in scanned `--source-dir` files (respects dynamic prefix patterns like ``t(`errors.${code}`)``). |

## CLI Usage

### Audit Locales (Table Output)

```bash
i18n-key-drift audit ./locales --base en --source-dir ./src
```

Sample output:

```text
Base locale: en (8 keys)
Locales dir: locales

LOCALE | COVERAGE | PRESENT | MISSING | EXTRA | EMPTY | UNTRANSLATED | PLACEHOLDER | ICU | HTML
-------+----------+---------+---------+-------+-------+--------------+-------------+-----+-----
es     | 75.0%    | 6/8     | 1       | 1     | 1     | 1            | 1           | 1   | 1

SEVERITY | RULE                 | LOCALE | LOCATION  | KEY           | MESSAGE
---------+----------------------+--------+-----------+---------------+---------------------------------------------------------------
ERROR    | EMPTY_TRANSLATION    | es     | es.json:9 | empty_check   | Empty translation for key 'empty_check'.
ERROR    | BROKEN_ICU_SYNTAX    | es     | es.json:7 | items         | Broken ICU syntax in 'items': Unclosed '{' starting at index 0.
ERROR    | MISSING_KEY          | es     | es.json   | nav.settings  | Missing translation key 'nav.settings' (defined in 'en').
ERROR    | HTML_TAG_MISMATCH    | es     | es.json:8 | notice        | HTML tag mismatch in 'notice': Missing HTML tags: <strong> (expected 1, got 0). Extra HTML tags: <em> (expected 0, got 1).
ERROR    | PLACEHOLDER_MISMATCH | es     | es.json:6 | welcome       | Placeholder mismatch in 'welcome': missing {{name}}; extra {{nombre}}.
WARNING  | UNTRANSLATED_COPY    | es     | es.json:3 | nav.home      | Untranslated copy in 'nav.home': value is identical to 'en'.
WARNING  | EXTRA_KEY            | es     | es.json:4 | nav.extra_tab | Extra key 'nav.extra_tab' not present in base locale 'en'.
WARNING  | UNUSED_KEY           | en     | en.json:10| unused_banner | Base locale key 'unused_banner' was not referenced in src.

Summary: 5 error(s), 3 warning(s), 0 note(s)
```

### Generate SARIF 2.1.0 for GitHub Code Scanning

```bash
i18n-key-drift audit ./locales --base en --format sarif --output i18n-drift.sarif
```

### Sync Missing Keys with `sync-skeleton`

Preview changes without touching files:

```bash
i18n-key-drift sync-skeleton ./locales --base en --fill todo --dry-run
```

Write missing keys to existing locales and scaffold a new `de.json`:

```bash
i18n-key-drift sync-skeleton ./locales --base en --locales es,fr,de --fill empty --prune-extra
```

### Print Coverage Stats Only

```bash
i18n-key-drift stats ./locales --base en
```

## Subcommand and Flag Reference

| Subcommand | Flag | Default | Description |
| --- | --- | --- | --- |
| `audit` | `--base LOCALE` | `en` | Reference base locale. |
| `audit` | `--locales a,b` | all non-base | Restrict audit to specific target locales. |
| `audit` | `--format {table,json,sarif}` | `table` | Output serialization format. |
| `audit` | `--source-dir DIR` | none | Scan source files for unused base keys. |
| `audit` | `--fail-on {error,warning,never}` | `error` | Exit code 1 threshold. |
| `audit` | `--ignore-rule RULE` | none | Suppress one or more rule IDs (repeatable or CSV). |
| `audit` | `--ignore-key GLOB` | none | Exclude matching keys using glob patterns (repeatable). |
| `audit` | `--min-untranslated-len N` | `4` | Minimum string length for untranslated copy checks. |
| `audit` | `--no-untranslated`, `--no-extra`, `--no-html`, `--no-icu`, `--no-placeholders` | false | Disable individual check categories. |
| `audit` | `--output FILE` | stdout | Write formatted output to a UTF-8 file. |
| `sync-skeleton` | `--base LOCALE` | `en` | Reference base locale. |
| `sync-skeleton` | `--locales a,b` | existing targets | Target locales to sync (creates missing target files when named). |
| `sync-skeleton` | `--fill {empty,todo,base}` | `empty` | Value inserted for missing string keys (`""`, `"[TODO] <base>"`, or `<base>`). |
| `sync-skeleton` | `--prune-extra` | false | Remove keys absent from the base locale. |
| `sync-skeleton` | `--dry-run` | false | Report planned additions and removals without writing files. |
| `sync-skeleton` | `--format {table,json}` | `table` | Output format. |
| `stats` | `--base LOCALE` | `en` | Reference base locale. |
| `stats` | `--locales a,b` | all non-base | Target locales to summarize. |
| `stats` | `--format {table,json}` | `table` | Output format. |

## Exit Codes

- `0`: Audit passed within the `--fail-on` threshold, or command succeeded.
- `1`: Audit found issues at or above the `--fail-on` threshold.
- `2`: Invalid CLI arguments, unknown rule ID, missing directory, or missing base locale.

## Development

```bash
ruff format --check src tests
ruff check src tests
pytest -q
```

## License

MIT
