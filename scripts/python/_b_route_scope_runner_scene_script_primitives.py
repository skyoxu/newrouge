"""Scope runner scene script primitives."""

from __future__ import annotations

from pathlib import Path


def _resolve_button_target(_owner, raw_ref: str, owner_path: str, button_nodes: list[str]) -> str | None:
    cleaned = raw_ref.strip().lstrip("%$")
    if not cleaned:
        return None
    candidates: list[str] = []
    if owner_path in {"", "."}:
        candidates.append(cleaned)
    else:
        candidates.append(f"{owner_path}/{cleaned}")
        candidates.append(cleaned)
    for cand in candidates:
        if cand in button_nodes:
            return cand
    # Match unique node name (e.g. %ClaimButton) or trailing path segment if unambiguous.
    tail_matches = [bp for bp in button_nodes if bp == cleaned or bp.endswith("/" + cleaned)]
    if len(tail_matches) == 1:
        return tail_matches[0]
    return None


def _extract_brace_block(_owner, text: str, open_brace_idx: int) -> str:
    depth = 0
    for idx in range(open_brace_idx, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_idx : idx + 1]
    return ""


def _find_cs_pressed_helper_methods(_owner, masked_cs: str) -> set[str]:
    helpers: set[str] = set()
    for m in _owner._CS_BUTTON_HELPER_DECL_RE.finditer(masked_cs):
        method_name, param_name = m.group(1), m.group(2)
        body = _owner._extract_brace_block(masked_cs, m.end() - 1)
        if not body:
            continue
        p_esc = _owner.re.escape(param_name)
        if _owner.re.search(rf"\b{p_esc}\s*(?:\?\.|\.)\s*Pressed\s*\+=", body) or _owner.re.search(
            rf"\b{p_esc}\s*(?:\?\.|\.)\s*Connect\s*\(", body
        ):
            helpers.add(method_name)
    return helpers


def _collect_preloaded_scripts(_owner, snapshot_root: Path, initial_scripts: list[str]) -> set[str]:
    found: set[str] = set()
    queue = list(initial_scripts)
    seen: set[str] = {s.casefold() for s in initial_scripts}
    while queue:
        cur = queue.pop(0)
        try:
            sfile = _owner.safe_path(snapshot_root, cur)
        except ValueError:
            continue
        if not sfile.is_file():
            continue
        raw_text = sfile.read_text(encoding="utf-8", errors="replace")
        no_comments = _owner._strip_comments(raw_text, is_cs=cur.endswith(".cs"), mask_strings=False)
        for m in _owner._SCRIPT_PRELOAD_RE.finditer(no_comments):
            target_rel = m.group(1).strip()
            if not target_rel:
                continue
            cf = target_rel.casefold()
            if cf not in seen:
                seen.add(cf)
                found.add(target_rel)
                queue.append(target_rel)
    return found
