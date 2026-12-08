"""Chapter6 recovery eligibility."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_recovery_master_for_eligibility(_owner, root_path, master_rel, entity_id):
    try:
        master_path = _owner.inventory.safe_input(root_path, master_rel, allow_logs=False)
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        diag = _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected=master_rel,
            actual={"error": str(exc), "return_stage": "3C"},
            resume_ref=master_rel,
        )
        return None, {
            "ok": False,
            "task_status": None,
            "self_done_required": False,
            "required_dependencies": [],
            "transitive_dependencies": [],
            "incomplete_dependencies": [],
            "reason_code": _owner.codec.ReasonCode.UNSAFE_PATH.value,
            "reason": "tasks_master_unsafe_path",
            "return_stage": "3C",
            "diagnostics": [diag],
        }
    master_doc = _owner._safe_read_json(master_path)
    if master_doc is None:
        code = _owner.codec.ReasonCode.INVALID_JSON if master_path.is_file() else _owner.codec.ReasonCode.FILE_NOT_FOUND
        diag = _owner._diag(
            code,
            stage=_owner.codec.Stage.DECODE if master_path.is_file() else _owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected="readable .taskmaster/tasks/tasks.json",
            actual={"exists": master_path.exists(), "return_stage": "3C"},
            resume_ref=master_rel,
        )
        return None, {
            "ok": False,
            "task_status": None,
            "self_done_required": False,
            "required_dependencies": [],
            "transitive_dependencies": [],
            "incomplete_dependencies": [],
            "reason_code": code.value,
            "reason": "tasks_master_invalid_json" if master_path.is_file() else "tasks_master_missing",
            "return_stage": "3C",
            "diagnostics": [diag],
        }
    return master_doc, None


def _identify_recovery_eligible_task(_owner, master_doc, tid, entity_id, master_rel):
    master_tasks = ((master_doc.get("master") or {}).get("tasks") or []) if isinstance(master_doc.get("master"), dict) else []
    by_id: dict[int, dict[str, Any]] = {}
    for row in master_tasks:
        if isinstance(row, dict) and row.get("id") is not None:
            try:
                by_id[int(row["id"])] = row
            except (TypeError, ValueError):
                continue
    target = by_id.get(tid)
    if target is None:
        diag = _owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected=f"master task {tid} present in tasks.json",
            actual={"present": False, "return_stage": "3C"},
            resume_ref=master_rel,
        )
        return None, None, None, {
            "ok": False,
            "task_status": None,
            "self_done_required": False,
            "required_dependencies": [],
            "transitive_dependencies": [],
            "incomplete_dependencies": [],
            "reason_code": _owner.codec.ReasonCode.MAPPING_MISMATCH.value,
            "reason": "task_missing_from_master",
            "return_stage": "3C",
            "diagnostics": [diag],
        }

    task_status = str(target.get("status") or "").strip().lower()
    if task_status in _owner._INELIGIBLE_TASK_STATUSES:
        diag = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"eligible_task_status": True, "return_stage": "3C"},
            actual={"task_status": task_status, "return_stage": "3C"},
            resume_ref=master_rel,
        )
        return None, None, None, {
            "ok": False,
            "task_status": task_status,
            "self_done_required": False,
            "required_dependencies": [],
            "transitive_dependencies": [],
            "incomplete_dependencies": [],
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "reason": f"task_status_ineligible:{task_status}",
            "return_stage": "3C",
            "diagnostics": [diag],
        }
    return by_id, target, task_status, None


def _collect_live_recovery_dependency_status(_owner, root_path, tid, target, by_id):
    req_deps = _owner._effective_dependencies_for_task(root_path, tid, target)
    visited: set[int] = set()
    queue: list[int] = sorted(req_deps)
    incomplete: list[dict[str, Any]] = []
    while queue:
        dep_id = queue.pop(0)
        if dep_id in visited or dep_id == tid:
            continue
        visited.add(dep_id)
        dep_row = by_id.get(dep_id)
        dep_status = str((dep_row or {}).get("status") or "missing").strip().lower()
        if dep_row is None or dep_status != "done":
            incomplete.append({"dependency_id": dep_id, "status": dep_status})
            continue
        for nxt_dep in sorted(_owner._effective_dependencies_for_task(root_path, dep_id, dep_row)):
            if nxt_dep not in visited and nxt_dep != tid:
                queue.append(nxt_dep)
    return req_deps, visited, incomplete


def _effective_dependencies_for_task(
    _owner, root_path: Path, cur_tid: int, row: dict[str, Any],
) -> set[int]:
    deps: set[int] = set()
    for raw_dep in row.get("dependencies") or []:
        try:
            dep_int = int(raw_dep)
            if dep_int != cur_tid:
                deps.add(dep_int)
        except (TypeError, ValueError):
            continue
    rec_path = root_path / _owner.ch5_b.DEFAULT_RECONCILIATION_DIR / f"task-{cur_tid}.json"
    rec_doc = _owner._safe_read_json(rec_path)
    if isinstance(rec_doc, dict):
        dep_rows = rec_doc.get("dependency_decisions")
        if not isinstance(dep_rows, list):
            dep_rows = (
                (rec_doc.get("decisions") or {}).get("dependency_decisions")
                if isinstance(rec_doc.get("decisions"), dict)
                else []
            )
        for drow in dep_rows or []:
            if not isinstance(drow, dict):
                continue
            action = str(drow.get("action") or "").strip().lower()
            raw_dep = drow.get("dependency_id")
            try:
                dep_int = int(raw_dep)
            except (TypeError, ValueError):
                continue
            if dep_int == cur_tid:
                continue
            if action == "keep":
                deps.add(dep_int)
            elif action in {"remove", "drop", "defer"}:
                deps.discard(dep_int)
    return deps


def _check_task_and_dependency_eligibility(
    _owner, root_path: Path, tid: int, *, gate_res: dict[str, Any] | None,
) -> dict[str, Any]:
    """Recompute live Task and multi-hop transitive dependency eligibility from tasks.json without requiring self done."""
    entity_id = str(tid)
    master_rel = _owner.task_resolver.TRIPLET["master"]
    master_doc, blocked = _read_recovery_master_for_eligibility(_owner, root_path, master_rel, entity_id)
    if blocked is not None:
        return blocked
    by_id, target, task_status, blocked = (
        _identify_recovery_eligible_task(_owner, master_doc, tid, entity_id, master_rel)
    )
    if blocked is not None:
        return blocked
    req_deps, visited, incomplete = _collect_live_recovery_dependency_status(_owner, root_path, tid, target, by_id)

    if incomplete:
        diag = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"required_dependencies_status": "done", "return_stage": "3C"},
            actual={"incomplete_dependencies": incomplete, "task_status": task_status, "return_stage": "3C"},
            resume_ref=master_rel,
        )
        return {
            "ok": False,
            "task_status": task_status,
            "self_done_required": False,
            "required_dependencies": sorted(req_deps),
            "transitive_dependencies": sorted(visited),
            "incomplete_dependencies": incomplete,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "reason": f"dependency_not_done:{incomplete[0]['dependency_id']}:{incomplete[0]['status']}",
            "return_stage": "3C",
            "diagnostics": [diag],
        }

    requires_reverify = bool((gate_res or {}).get("requires_chapter6_reverification"))
    return {
        "ok": True,
        "task_status": task_status,
        "self_done_required": False,
        "required_dependencies": sorted(req_deps),
        "transitive_dependencies": sorted(visited),
        "incomplete_dependencies": [],
        "requires_chapter6_reverification": requires_reverify,
        "old_done_covers_new_obligations": False,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "eligible",
        "return_stage": None,
        "diagnostics": [],
    }
