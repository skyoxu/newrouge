"""Log references and clone seed."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_log_refs_recursive(_owner, obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        for val in obj.values():
            _owner._collect_log_refs_recursive(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _owner._collect_log_refs_recursive(item, out)
    elif type(obj) is str and obj.startswith("logs/"):
        out.add(obj.partition("#")[0])


def _seed_isolated_formal_repo(_owner, source_root: Path, temp_root: Path, plan_id: str, operation_id: str, read_target_op_id: str, commit_doc: dict[str, Any] | None) -> None:
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    for rel in _owner._formal_paths_for(plan_id, operation_id):
        _owner._write_temp_file(temp_root, rel, _owner._safe_read_bytes(source_root, rel, allow_logs=False))

    extra_rels: set[str] = {
        _owner.CUMULATIVE_SOURCE_SET_PATH,
        _owner.REWARD_SOURCE_SET_PATH,
        _owner.INCREMENTAL_GDD_PATH,
        _owner.BASELINE_GDD_PATH,
    }
    if isinstance(commit_doc, dict):
        for entry in commit_doc.get("authority") or []:
            if isinstance(entry, dict) and type(entry.get("path")) is str and not entry["path"].startswith("logs/"):
                extra_rels.add(entry["path"])
    for rel in sorted(extra_rels):
        try:
            raw = _owner._safe_read_bytes(source_root, rel, allow_logs=False)
            _owner._write_temp_file(temp_root, rel, raw)
        except (OSError, ValueError):
            pass

    if read_target_op_id != operation_id:
        for sub_dir in ("docs/planning/b-route/plans", "docs/planning/b-route/bindings", "docs/planning/b-route/commits"):
            for jpath in _owner._scan_bounded_json_paths(source_root, sub_dir, allow_logs=False):
                raw_j = _owner._safe_read_bytes(source_root, jpath, allow_logs=False)
                _owner._write_temp_file(temp_root, jpath, raw_j)
                if jpath.startswith("docs/planning/b-route/commits/"):
                    try:
                        c_obj = _owner.codec.strict_json_loads(raw_j)
                        for a_row in (c_obj.get("authority") or []) if isinstance(c_obj, dict) else []:
                            ap = a_row.get("path") if isinstance(a_row, dict) else None
                            if type(ap) is str and not ap.startswith("logs/"):
                                _owner._write_temp_file(temp_root, ap, _owner._safe_read_bytes(source_root, ap, allow_logs=False))
                        for t_row in (c_obj.get("targets") or []) if isinstance(c_obj, dict) else []:
                            tp = t_row.get("path") if isinstance(t_row, dict) else None
                            if type(tp) is str and not tp.startswith("logs/"):
                                _owner._write_temp_file(temp_root, tp, _owner._safe_read_bytes(source_root, tp, allow_logs=False))
                    except (OSError, ValueError, _owner.codec.CodecError):
                        pass
        for trel in (_owner.TASKS_MASTER_PATH, _owner.TASKS_BACK_PATH, _owner.TASKS_GAMEPLAY_PATH):
            try:
                _owner._write_temp_file(temp_root, trel, _owner._safe_read_bytes(source_root, trel, allow_logs=False))
            except (OSError, ValueError):
                pass
    elif isinstance(commit_doc, dict) and len(commit_doc.get("authority") or []) > 50:
        # Trim unreferenced mailbox/archive log pins inside the private temp probe so isolated contract probes run in <0.5s
        referenced_logs: set[str] = set()
        for f_rel in (plan_rel, _owner.POLICY_PATH, _owner.ORIGINS_PATH):
            try:
                _owner._collect_log_refs_recursive(_owner.codec.strict_json_loads(_owner._safe_read_bytes(temp_root, f_rel)), referenced_logs)
            except (OSError, ValueError, _owner.codec.CodecError):
                pass
        compact_rcpt = _owner.copy.deepcopy(commit_doc)
        compact_rcpt["authority"] = [
            pin for pin in (commit_doc.get("authority") or [])
            if isinstance(pin, dict)
            and (
                not str(pin.get("path") or "").startswith("logs/")
                or str(pin.get("path") or "") in referenced_logs
            )
        ]
        rcpt_raw = _owner._encode_json_bytes(compact_rcpt)
        rcpt_dg = _owner.codec.raw_digest(rcpt_raw)
        _owner._write_temp_file(temp_root, commit_rel, rcpt_raw)
        cat_compact = _owner.codec.strict_json_loads(_owner._safe_read_bytes(temp_root, _owner.CATALOG_PATH))
        for sh in cat_compact.get("scope_heads") or []:
            if isinstance(sh, dict) and isinstance(sh.get("receipt_ref"), dict):
                if sh["receipt_ref"].get("entity_id") == operation_id:
                    sh["receipt_ref"]["digest"] = rcpt_dg
        _owner._write_temp_file(temp_root, _owner.CATALOG_PATH, _owner._encode_json_bytes(cat_compact))
