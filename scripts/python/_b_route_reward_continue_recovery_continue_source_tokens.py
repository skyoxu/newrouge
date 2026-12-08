"""Continue source tokens."""

from __future__ import annotations

def _strip_cs_comments_safe(_owner, text: str) -> str:
    """Strip C# // and /* */ comments while preserving string literals like user:// paths."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_dq = False
    in_sq = False
    verbatim = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_dq:
            out.append(ch)
            if verbatim:
                if ch == '"' and nxt == '"':
                    out.append(nxt)
                    i += 2
                    continue
                if ch == '"':
                    in_dq = False
                    verbatim = False
            else:
                if ch == "\\" and i + 1 < n:
                    out.append(nxt)
                    i += 2
                    continue
                if ch == '"':
                    in_dq = False
            i += 1
            continue
        if in_sq:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_sq = False
            i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i = min(n, i + 2)
            continue
        if ch == "@" and nxt == '"':
            in_dq = True
            verbatim = True
            out.append('@"')
            i += 2
            continue
        if ch == '"':
            in_dq = True
            verbatim = False
            out.append(ch)
            i += 1
            continue
        if ch == "'":
            in_sq = True
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_cs_fortest_methods(_owner, clean_text: str) -> str:
    """Remove balanced public *ForTest(...) method declarations from comment-stripped C#."""
    result = clean_text
    while True:
        match = _owner._CS_FORTEST_DECL_RE.search(result)
        if not match:
            break
        body = _owner.reward_adapter._extract_cs_method_body(result[match.start() :], match.group(0))
        if not body:
            break
        result = result[: match.start()] + result[match.start() + len(body) :]
    return result


def _find_cs_production_forbidden_hits(_owner, clean_text: str, *, allow_fortest_decls: bool, allowed_legacy_fields: frozenset[str]) -> list[str]:
    region = _owner._strip_cs_fortest_methods(clean_text) if allow_fortest_decls else clean_text
    hits: list[str] = []
    for pattern in (_owner._CS_FORTEST_CALL_RE, _owner._CS_FORTEST_STRING_DISPATCH_RE):
        for match in pattern.finditer(region):
            sym = match.group(0).rstrip("(").strip().strip("\"'")
            if sym and sym not in hits:
                hits.append(sym)
    for match in _owner._CS_FORTEST_DELEGATE_REF_RE.finditer(region):
        sym = match.group(0).strip()
        if allow_fortest_decls and sym in allowed_legacy_fields:
            continue
        if sym and sym not in hits:
            hits.append(sym)
    if not allow_fortest_decls:
        for match in _owner.reward_adapter._CS_FOR_TEST_ANY_RE.finditer(region):
            sym = match.group(0).strip().strip("\"'")
            if sym and sym not in hits:
                hits.append(sym)
    if "_reward_selection_state_by_context" in region:
        hits.append("_reward_selection_state_by_context")
    return hits
