from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

_ICU_FORMAT_TYPES: frozenset[str] = frozenset(
    {
        "plural",
        "select",
        "selectordinal",
        "number",
        "date",
        "time",
        "spellout",
        "ordinal",
        "duration",
        "choice",
    }
)

_PLURAL_KEYWORDS: frozenset[str] = frozenset({"zero", "one", "two", "few", "many", "other"})
_EXACT_SELECTOR_RE = re.compile(r"^=\d+(?:\.\d+)?$")
_IDENT_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_SELECT_KEY_RE = re.compile(r"^[^\s{}]+$")
_OFFSET_RE = re.compile(r"^offset\s*:\s*(\d+)\b")

_MUSTACHE_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")
_TEMPLATE_VAR_RE = re.compile(r"\$\{\s*([A-Za-z0-9_.-]+)\s*\}")
_PRINTF_NAMED_RE = re.compile(
    r"(?<!%)%\(([A-Za-z0-9_.-]+)\)[#0\- +]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?([diouxXeEfFgGcrsba])"
)
_PRINTF_INDEXED_RE = re.compile(
    r"(?<!%)%(\d+)\$[#0\- +]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?([diouxXeEfFgGcrsba])"
)
_PRINTF_SEQ_RE = re.compile(
    r"(?<!%)%(?!\()(?![0-9]+\$)[#0\- +]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?([diouxXeEfFgGcrsba])"
)

_HTML_TAG_RE = re.compile(
    r"<(/?)([A-Za-z][A-Za-z0-9-]*)(?:\s+(?:[^<>\"']|\"[^\"]*\"|'[^']*')*)?\s*(/?)>"
)

_VOID_HTML_TAGS: frozenset[str] = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)

_URL_OR_EMAIL_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|\b[\w.+-]+@[\w-]+\.[\w.-]+\b)", re.IGNORECASE
)
_ALPHA_WORD_RE = re.compile(r"[A-Za-z\u00C0-\u024F\u0400-\u04FF\u0600-\u06FF]{2,}")


@dataclass(frozen=True)
class IcuValidationResult:
    valid: bool
    errors: tuple[str, ...]
    variables: frozenset[str]


def _skip_icu_quoted(text: str, pos: int) -> int:
    """Advance past ICU single-quote escaped literal starting at pos (text[pos] == \"'\")."""
    length = len(text)
    if pos + 1 >= length:
        return pos + 1
    nxt = text[pos + 1]
    if nxt == "'":
        return pos + 2
    if nxt in ("{", "}", "#"):
        i = pos + 2
        while i < length:
            if text[i] == "'":
                if i + 1 < length and text[i + 1] == "'":
                    i += 2
                    continue
                return i + 1
            i += 1
        return length
    return pos + 1


def _find_matching_brace(text: str, open_pos: int) -> int:
    """Return index of matching '}' for text[open_pos] == '{', or -1 if unclosed."""
    depth = 0
    i = open_pos
    length = len(text)
    while i < length:
        ch = text[i]
        if ch == "'":
            i = _skip_icu_quoted(text, i)
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _split_top_level_commas(inner: str, max_splits: int = 2) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    length = len(inner)
    while i < length:
        ch = inner[i]
        if ch == "'":
            end = _skip_icu_quoted(inner, i)
            buf.append(inner[i:end])
            i = end
            continue
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0 and len(parts) < max_splits:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def _validate_icu_segment(
    text: str,
    errors: list[str],
    variables: set[str],
    *,
    allow_mustache: bool = True,
) -> None:
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if ch == "'":
            i = _skip_icu_quoted(text, i)
            continue
        if ch == "$" and i + 1 < length and text[i + 1] == "{":
            close_idx = text.find("}", i + 2)
            if close_idx == -1:
                errors.append(f"Unclosed template placeholder starting at index {i}.")
                return
            i = close_idx + 1
            continue
        if ch == "{":
            if allow_mustache and i + 1 < length and text[i + 1] == "{":
                close_double = text.find("}}", i + 2)
                if close_double == -1:
                    errors.append(f"Unclosed double-mustache '{{{{' at index {i}.")
                    return
                inner_mustache = text[i + 2 : close_double].strip()
                if not inner_mustache or not _IDENT_RE.match(inner_mustache):
                    errors.append(
                        f"Invalid mustache placeholder '{{{{{inner_mustache}}}}}' at index {i}."
                    )
                i = close_double + 2
                continue

            close_pos = _find_matching_brace(text, i)
            if close_pos == -1:
                errors.append(f"Unclosed '{{' starting at index {i}.")
                return

            inner = text[i + 1 : close_pos]
            _validate_icu_block(inner, errors, variables)
            i = close_pos + 1
            continue
        if ch == "}":
            errors.append(f"Unexpected closing '}}' at index {i}.")
            i += 1
            continue
        i += 1


def _validate_icu_block(inner: str, errors: list[str], variables: set[str]) -> None:
    if not inner.strip():
        errors.append("Empty '{}' placeholder block.")
        return

    parts = _split_top_level_commas(inner, max_splits=2)
    arg_name = parts[0].strip()
    if not arg_name or not _IDENT_RE.match(arg_name):
        errors.append(f"Invalid ICU argument name '{arg_name}'.")
        return

    variables.add(arg_name)
    if len(parts) == 1:
        return

    fmt_type = parts[1].strip().lower()
    if fmt_type not in _ICU_FORMAT_TYPES:
        errors.append(f"Unknown ICU format type '{fmt_type}' for argument '{arg_name}'.")
        return

    if fmt_type in ("plural", "select", "selectordinal"):
        if len(parts) < 3 or not parts[2].strip():
            errors.append(f"ICU '{fmt_type}' block for '{arg_name}' is missing selector branches.")
            return
        _validate_icu_branches(fmt_type, arg_name, parts[2], errors, variables)


def _validate_icu_branches(
    fmt_type: str,
    arg_name: str,
    body: str,
    errors: list[str],
    variables: set[str],
) -> None:
    pos = 0
    length = len(body)

    while pos < length and body[pos].isspace():
        pos += 1

    if fmt_type in ("plural", "selectordinal"):
        offset_match = _OFFSET_RE.match(body[pos:])
        if offset_match:
            pos += offset_match.end()
            while pos < length and body[pos].isspace():
                pos += 1

    selectors: list[str] = []
    while pos < length:
        while pos < length and body[pos].isspace():
            pos += 1
        if pos >= length:
            break

        sel_start = pos
        while pos < length and not body[pos].isspace() and body[pos] not in ("{", "}"):
            pos += 1
        selector = body[sel_start:pos]
        if not selector:
            errors.append(
                f"Expected selector in ICU '{fmt_type}' block for "
                f"'{arg_name}', found '{body[pos]}'."
            )
            return

        if fmt_type in ("plural", "selectordinal"):
            if selector not in _PLURAL_KEYWORDS and not _EXACT_SELECTOR_RE.match(selector):
                errors.append(
                    f"Invalid {fmt_type} selector '{selector}' for argument '{arg_name}'."
                )
        elif not _SELECT_KEY_RE.match(selector):
            errors.append(f"Invalid select selector '{selector}' for argument '{arg_name}'.")

        while pos < length and body[pos].isspace():
            pos += 1

        if pos >= length or body[pos] != "{":
            errors.append(
                f"Expected '{{' after selector '{selector}' in ICU "
                f"'{fmt_type}' block for '{arg_name}'."
            )
            return

        close_pos = _find_matching_brace(body, pos)
        if close_pos == -1:
            errors.append(
                f"Unclosed branch '{{' for selector '{selector}' in ICU "
                f"'{fmt_type}' block for '{arg_name}'."
            )
            return

        branch_text = body[pos + 1 : close_pos]
        selectors.append(selector)
        _validate_icu_segment(branch_text, errors, variables, allow_mustache=True)
        pos = close_pos + 1

    if not selectors:
        errors.append(f"ICU '{fmt_type}' block for '{arg_name}' defines no branches.")
    elif "other" not in selectors:
        errors.append(
            f"ICU '{fmt_type}' block for '{arg_name}' is missing required 'other' branch."
        )


def validate_icu_message(text: str) -> IcuValidationResult:
    """Validate ICU MessageFormat syntax and collect ICU argument names."""
    errors: list[str] = []
    variables: set[str] = set()
    _validate_icu_segment(text, errors, variables, allow_mustache=True)
    return IcuValidationResult(
        valid=len(errors) == 0,
        errors=tuple(errors),
        variables=frozenset(variables),
    )


def extract_placeholders(text: str) -> dict[str, int]:
    """Extract normalized placeholder signatures and occurrence rules from a string.

    Named placeholders (ICU, mustache, template, named/indexed printf) are recorded
    with presence count 1 so plural branches that omit a variable in `=0` do not cause
    false mismatches. Unnamed sequential printf placeholders (%s, %d, etc.) keep exact counts.
    """
    placeholders: dict[str, int] = {}

    # 1. Double-mustache placeholders: {{name}}
    for match in _MUSTACHE_RE.finditer(text):
        placeholders[f"{{{{{match.group(1)}}}}}"] = 1

    # 2. Template literals: ${name}
    for match in _TEMPLATE_VAR_RE.finditer(text):
        placeholders[f"${{{match.group(1)}}}"] = 1

    # 3. Single-brace / ICU variables (from ICU parser)
    icu_res = validate_icu_message(text)
    for var in icu_res.variables:
        placeholders[f"{{{var}}}"] = 1

    # 4. Printf placeholders (strip escaped %% first)
    without_escaped_pct = text.replace("%%", "")
    for match in _PRINTF_NAMED_RE.finditer(without_escaped_pct):
        key = f"%({match.group(1)}){match.group(2)}"
        placeholders[key] = 1

    for match in _PRINTF_INDEXED_RE.finditer(without_escaped_pct):
        key = f"%{match.group(1)}${match.group(2)}"
        placeholders[key] = 1

    seq_counts: Counter[str] = Counter()
    for match in _PRINTF_SEQ_RE.finditer(without_escaped_pct):
        seq_counts[f"%{match.group(1)}"] += 1
    for key, count in seq_counts.items():
        placeholders[key] = count

    return placeholders


def compare_placeholders(base_text: str, target_text: str) -> tuple[list[str], list[str]]:
    """Return (missing_in_target, extra_in_target) placeholder tokens."""
    base_ph = extract_placeholders(base_text)
    target_ph = extract_placeholders(target_text)

    missing: list[str] = []
    extra: list[str] = []

    all_keys = sorted(set(base_ph) | set(target_ph))
    for token in all_keys:
        b_cnt = base_ph.get(token, 0)
        t_cnt = target_ph.get(token, 0)
        if b_cnt > t_cnt:
            diff = b_cnt - t_cnt
            missing.append(f"{token} (x{diff})" if diff > 1 else token)
        elif t_cnt > b_cnt:
            diff = t_cnt - b_cnt
            extra.append(f"{token} (x{diff})" if diff > 1 else token)

    return missing, extra


@dataclass(frozen=True)
class HtmlCheckResult:
    balanced: bool
    balance_errors: tuple[str, ...]
    tags: Counter[str]


def inspect_html_tags(text: str) -> HtmlCheckResult:
    """Inspect inline HTML tags and check opening/closing balance."""
    stack: list[str] = []
    tag_counts: Counter[str] = Counter()
    errors: list[str] = []

    for match in _HTML_TAG_RE.finditer(text):
        is_closing = bool(match.group(1))
        tag_name = match.group(2).lower()
        is_self_closing = bool(match.group(3))

        if is_closing:
            if not stack:
                errors.append(f"Unexpected closing tag '</{tag_name}>'.")
            elif stack[-1] == tag_name:
                stack.pop()
            elif tag_name in stack:
                unclosed = stack.pop()
                errors.append(
                    f"Mismatched closing tag '</{tag_name}>' before closing '<{unclosed}>'."
                )
                while stack and stack[-1] != tag_name:
                    stack.pop()
                if stack and stack[-1] == tag_name:
                    stack.pop()
            else:
                errors.append(f"Unexpected closing tag '</{tag_name}>'.")
        else:
            tag_counts[tag_name] += 1
            if not is_self_closing and tag_name not in _VOID_HTML_TAGS:
                stack.append(tag_name)

    for unclosed in reversed(stack):
        errors.append(f"Unclosed HTML tag '<{unclosed}>'.")

    return HtmlCheckResult(
        balanced=len(errors) == 0,
        balance_errors=tuple(errors),
        tags=tag_counts,
    )


def compare_html_tags(base_text: str, target_text: str) -> list[str]:
    """Compare HTML tags between base and target strings; return list of mismatch messages."""
    base_info = inspect_html_tags(base_text)
    target_info = inspect_html_tags(target_text)
    issues: list[str] = []

    if not target_info.balanced:
        issues.extend(target_info.balance_errors)

    all_tags = sorted(set(base_info.tags) | set(target_info.tags))
    missing_tags: list[str] = []
    extra_tags: list[str] = []
    for tag in all_tags:
        b_cnt = base_info.tags.get(tag, 0)
        t_cnt = target_info.tags.get(tag, 0)
        if b_cnt > t_cnt:
            missing_tags.append(f"<{tag}> (expected {b_cnt}, got {t_cnt})")
        elif t_cnt > b_cnt:
            extra_tags.append(f"<{tag}> (expected {b_cnt}, got {t_cnt})")

    if missing_tags:
        issues.append(f"Missing HTML tags: {', '.join(missing_tags)}.")
    if extra_tags:
        issues.append(f"Extra HTML tags: {', '.join(extra_tags)}.")

    return issues


def is_untranslated_copy(
    base_text: str,
    target_text: str,
    *,
    min_length: int = 4,
) -> bool:
    """Return True if target_text appears to be an untranslated copy of base_text."""
    base_clean = base_text.strip()
    target_clean = target_text.strip()
    if not base_clean or base_clean != target_clean:
        return False
    if len(base_clean) < min_length:
        return False

    # Strip URLs, emails, HTML tags, and interpolation tokens before checking for prose.
    stripped = _URL_OR_EMAIL_RE.sub(" ", base_clean)
    stripped = _HTML_TAG_RE.sub(" ", stripped)
    stripped = _MUSTACHE_RE.sub(" ", stripped)
    stripped = _TEMPLATE_VAR_RE.sub(" ", stripped)
    stripped = _PRINTF_NAMED_RE.sub(" ", stripped)
    stripped = _PRINTF_INDEXED_RE.sub(" ", stripped)
    stripped = _PRINTF_SEQ_RE.sub(" ", stripped)
    stripped = re.sub(r"\{[^{}]*\}", " ", stripped)
    stripped = stripped.strip()

    words = _ALPHA_WORD_RE.findall(stripped)
    if not words:
        return False

    # Ignore single short ALL-CAPS acronyms/codes like "JSON", "HTTP", "UUID".
    return not (len(words) == 1 and words[0].isupper() and len(words[0]) <= 4)
