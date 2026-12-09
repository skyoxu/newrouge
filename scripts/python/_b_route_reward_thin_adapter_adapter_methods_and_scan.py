"""Adapter methods and scan."""

from __future__ import annotations

from typing import Any


def _extract_cs_method_body(_owner, clean_text: str, signature_prefix: str) -> str:
    """Extract a full C# method declaration and balanced { ... } body."""
    pos = clean_text.find(signature_prefix)
    if pos < 0:
        return ""
    length = len(clean_text)
    idx = pos
    in_dq = False
    in_sq = False
    verbatim = False
    depth = 0
    started = False
    while idx < length:
        ch = clean_text[idx]
        if in_dq:
            if verbatim:
                if ch == '"':
                    if idx + 1 < length and clean_text[idx + 1] == '"':
                        idx += 2
                        continue
                    in_dq = False
                    verbatim = False
            else:
                if ch == "\\":
                    idx += 2
                    continue
                if ch == '"':
                    in_dq = False
            idx += 1
            continue
        if in_sq:
            if ch == "\\":
                idx += 2
                continue
            if ch == "'":
                in_sq = False
            idx += 1
            continue
        if ch == "@" and idx + 1 < length and clean_text[idx + 1] == '"':
            in_dq = True
            verbatim = True
            idx += 2
            continue
        if ch == '"':
            in_dq = True
            verbatim = False
            idx += 1
            continue
        if ch == "'":
            in_sq = True
            idx += 1
            continue
        if ch == "{":
            depth += 1
            started = True
        elif ch == "}":
            if started:
                depth -= 1
                if depth == 0:
                    return clean_text[pos : idx + 1]
        idx += 1
    return ""


def _find_gd_production_forbidden_hits(_owner, text: str, *, allow_snapshot_def: bool) -> list[dict[str, Any]]:
    """Scan GDScript outside explicit *ForTest function bodies for forbidden production hooks."""
    cleaned_lines = _owner._strip_gd_comments(text).splitlines()
    hits: list[dict[str, _owner.Any]] = []
    current_func: str | None = None
    for lineno, line in enumerate(cleaned_lines, start=1):
        stripped = line.lstrip(" \t")
        is_top_level = len(line) == len(stripped) and bool(stripped)
        scan_line = line
        if is_top_level:
            m = _owner._GD_FUNC_HEADER_RE.match(stripped)
            if m:
                current_func = m.group(1)
                if current_func.endswith("ForTest"):
                    continue
                if allow_snapshot_def and current_func == "GetRewardOfferSnapshotForScene":
                    scan_line = stripped[m.end() - 1 :]
            elif stripped.startswith(("class ", "signal ", "var ", "const ", "enum ", "@")):
                current_func = None
        if current_func is not None and current_func.endswith("ForTest"):
            continue
        seen_on_line: set[str] = set()
        for match in _owner._GD_GENERIC_FORTEST_RE.finditer(scan_line):
            sym = match.group(0).strip("\"'")
            if sym not in seen_on_line:
                seen_on_line.add(sym)
                hits.append({
                    "line": lineno,
                    "function": current_func or "<module>",
                    "symbol": sym,
                })
        if _owner._GD_SNAPSHOT_CALL_RE.search(scan_line):
            if "GetRewardOfferSnapshotForScene" not in seen_on_line:
                seen_on_line.add("GetRewardOfferSnapshotForScene")
                hits.append({
                    "line": lineno,
                    "function": current_func or "<module>",
                    "symbol": "GetRewardOfferSnapshotForScene",
                })
        if _owner._GD_MUTABLE_STATE_RE.search(scan_line):
            if "_reward_selection_state_by_context" not in seen_on_line:
                seen_on_line.add("_reward_selection_state_by_context")
                hits.append({
                    "line": lineno,
                    "function": current_func or "<module>",
                    "symbol": "_reward_selection_state_by_context",
                })
    return hits
