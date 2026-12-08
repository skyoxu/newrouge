"""Defect routing triplet refs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _extract_refs_from_acceptance(_owner, items: list[str]) -> list[str]:
    refs: list[str] = []
    for item in items:
        if not isinstance(item, str):
            continue
        for match in _owner._REFS_TOKEN_RE.finditer(item):
            tail = match.group(1)
            for token in _owner.re.split(r"[\s,;]+", tail):
                cleaned = _owner._norm_rel(token.strip("`\"'()[]"))
                if cleaned and ("/" in cleaned or cleaned.endswith((".cs", ".gd", ".md", ".json", ".py"))):
                    refs.append(cleaned)
    return sorted(set(refs))


def _load_triplet_for_task(_owner, root_path: Path, tid: int) -> dict[str, Any]:
    out: dict[str, Any] = {
        "master_doc": None,
        "back_doc": None,
        "gameplay_doc": None,
        "master_task": None,
        "back_task": None,
        "gameplay_task": None,
        "all_views": [],
    }
    for key, rel in _owner.task_resolver.TRIPLET.items():
        p = root_path / rel
        if not p.is_file():
            continue
        try:
            doc = _owner.codec.strict_json_loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        out[f"{key}_doc"] = doc
        if key == "master" and isinstance(doc, dict):
            tasks = ((doc.get("master") or {}).get("tasks") or []) if isinstance(doc.get("master"), dict) else []
            for row in tasks:
                if isinstance(row, dict):
                    try:
                        if int(row.get("id")) == tid:
                            out["master_task"] = row
                            break
                    except (TypeError, ValueError):
                        continue
        elif isinstance(doc, list):
            for row in doc:
                if isinstance(row, dict):
                    out["all_views"].append((key, row))
                    try:
                        if int(row.get("taskmaster_id")) == tid:
                            out[f"{key}_task"] = row
                    except (TypeError, ValueError):
                        continue
    return out


def _extract_owned_ref_paths(_owner, ref_obj: Any) -> list[str]:
    paths: list[str] = []
    if isinstance(ref_obj, str) and ref_obj.strip():
        paths.append(_owner._norm_rel(ref_obj))
    elif isinstance(ref_obj, dict):
        if isinstance(ref_obj.get("files"), list):
            for frow in ref_obj["files"]:
                if isinstance(frow, dict) and str(frow.get("path") or "").strip():
                    paths.append(_owner._norm_rel(str(frow["path"])))
        raw_ref = str(ref_obj.get("path") or ref_obj.get("ref") or "").strip()
        if raw_ref and not paths:
            paths.append(_owner._norm_rel(raw_ref))
    return paths
