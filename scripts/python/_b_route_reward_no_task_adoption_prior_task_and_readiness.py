"""Prior task and readiness."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _count_pre_created_task_or_readiness(_owner, root: Path, plan_doc: dict[str, Any] | None, commit_doc: dict[str, Any] | None, strict_pre_3c: bool) -> tuple[int, list[str]]:
    """Dynamically count any pre-created Reward change Task, binding, or Chapter 5 readiness hit."""
    hits: list[str] = []
    if isinstance(plan_doc, dict):
        if _owner._contains_key_recursive(plan_doc, "task_id") or _owner._contains_key_recursive(plan_doc, "task_ids"):
            hits.append("plan:task_id_present")
    if isinstance(commit_doc, dict):
        if commit_doc.get("binding_refs"):
            hits.append("commit:binding_refs_nonempty")
        for tgt in commit_doc.get("targets") or []:
            tpath = str(tgt.get("path") or "") if isinstance(tgt, dict) else ""
            if tpath.startswith((".taskmaster/", "Game.Core/", "Game.Godot/")) or "/bindings/" in tpath:
                hits.append(f"commit_target:{tpath}")
        for rpath in ((commit_doc.get("result") or {}).get("target_paths") or []):
            rp = str(rpath)
            if rp.startswith((".taskmaster/", "Game.Core/", "Game.Godot/")) or "/bindings/" in rp:
                hits.append(f"commit_result:{rp}")

    # Check legacy 1..133 tasks for injected fake-witness / delta markers in ALL modes
    try:
        t_raw = _owner._safe_read_bytes(root, _owner.TASKS_MASTER_PATH, allow_logs=False)
        t_doc = _owner.codec.strict_json_loads(t_raw)
        rows = ((t_doc.get("master") or {}).get("tasks") or []) if isinstance(t_doc, dict) else []
        for row in rows:
            if not isinstance(row, dict):
                continue
            tid = row.get("id")
            if type(tid) is int and 1 <= tid <= _owner.LEGACY_MASTER_TASK_COUNT:
                text_l = _owner.json.dumps(row, ensure_ascii=True).lower()
                if any(m in text_l for m in _owner._PREMATURE_DELTA_MARKERS):
                    hits.append(f"legacy_task_delta_marker:{tid}")
            elif strict_pre_3c and type(tid) is int and tid > _owner.LEGACY_MASTER_TASK_COUNT:
                hits.append(f"post_legacy_master_task:{tid}")
    except (OSError, ValueError, _owner.codec.CodecError):
        pass

    if strict_pre_3c:
        for bpath in _owner._scan_bounded_json_paths(root, "docs/planning/b-route/bindings", allow_logs=False):
            hits.append(f"binding:{bpath}")
        for rdir, allow_l in (
            ("docs/workflows/chapter5-readiness", False),
            ("docs/planning/chapter5", False),
            ("logs/ci/chapter5-readiness", True),
        ):
            for rpath in _owner._scan_bounded_json_paths(root, rdir, allow_logs=allow_l):
                try:
                    raw_r = _owner._safe_read_bytes(root, rpath, allow_logs=allow_l)
                    low_r = raw_r.decode("utf-8", errors="ignore").lower()
                    if any(m in low_r for m in _owner._PREMATURE_DELTA_MARKERS) or _owner.DEFAULT_PLAN_ID.lower() in low_r:
                        hits.append(f"readiness:{rpath}")
                except (OSError, ValueError):
                    continue

    unique_hits = sorted(set(hits))
    return len(unique_hits), unique_hits
