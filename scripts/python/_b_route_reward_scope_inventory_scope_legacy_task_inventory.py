"""Scope legacy task inventory."""

from __future__ import annotations

from typing import Any


def _inventory_legacy_scope_tasks(_owner, post_adoption_ctx, parsed_json):
    post_active = bool(post_adoption_ctx and post_adoption_ctx.get("active"))
    governed_b_ids_allowed = set(post_adoption_ctx.get("governed_b_task_ids", [])) if post_active else set()

    master_tasks = _owner._extract_master_tasks(parsed_json)
    back_tasks = parsed_json.get(".taskmaster/tasks/tasks_back.json")
    gp_tasks = parsed_json.get(".taskmaster/tasks/tasks_gameplay.json")
    back_list = back_tasks if isinstance(back_tasks, list) else []
    gp_list = gp_tasks if isinstance(gp_tasks, list) else []

    status_counts: dict[str, int] = {}
    legacy_status_counts: dict[str, int] = {}
    master_by_tid: dict[int, dict[str, _owner.Any]] = {}
    for t in master_tasks:
        tid = t.get("id")
        st = str(t.get("status", "unknown"))
        if type(tid) is int:
            master_by_tid[tid] = t
            if tid <= _owner.EXPECTED_EXISTING_MASTER_COUNT:
                legacy_status_counts[st] = legacy_status_counts.get(st, 0) + 1
        status_counts[st] = status_counts.get(st, 0) + 1

    back_by_tid = _owner._extract_view_by_tid(back_list)
    gp_by_tid = _owner._extract_view_by_tid(gp_list)

    missing_ref_ids = [tid for tid in _owner.INSPECTION_REFERENCE_TASK_IDS if tid not in master_by_tid]
    broken_ref_checks: list[dict[str, _owner.Any]] = []
    for tid in _owner.INSPECTION_REFERENCE_TASK_IDS:
        m = master_by_tid.get(tid)
        if m is None:
            broken_ref_checks.append({"task_id": tid, "issue": "missing_in_master"})
            continue
        if m.get("status") != "done":
            broken_ref_checks.append({
                "task_id": tid,
                "issue": "master_status_not_done",
                "actual_status": m.get("status"),
            })
        if tid in _owner.INSPECTION_REFERENCE_BACK_TASK_IDS and tid not in back_by_tid:
            broken_ref_checks.append({"task_id": tid, "issue": "missing_in_tasks_back"})
        if tid in _owner.INSPECTION_REFERENCE_GAMEPLAY_TASK_IDS and tid not in gp_by_tid:
            broken_ref_checks.append({"task_id": tid, "issue": "missing_in_tasks_gameplay"})
    return post_active, governed_b_ids_allowed, master_tasks, back_list, gp_list, status_counts, legacy_status_counts, master_by_tid, missing_ref_ids, broken_ref_checks


def _verify_scope_mature_task_refs(
    _owner, master_tasks, back_list, gp_list, status_counts, legacy_status_counts, master_by_tid,
    missing_ref_ids, broken_ref_checks, diagnostics,
):
    legacy_master_count = sum(1 for tid in master_by_tid if tid <= _owner.EXPECTED_EXISTING_MASTER_COUNT)
    mature_tasks_deleted = (
        len(master_tasks) < _owner.EXPECTED_EXISTING_MASTER_COUNT
        or legacy_master_count < _owner.EXPECTED_EXISTING_MASTER_COUNT
        or len(back_list) < _owner.EXPECTED_EXISTING_BACK_COUNT
        or len(gp_list) < _owner.EXPECTED_EXISTING_GAMEPLAY_COUNT
        or len(missing_ref_ids) > 0
        or legacy_status_counts.get("done", 0) < _owner.EXPECTED_EXISTING_MASTER_STATUSES["done"]
        or legacy_status_counts.get("cancelled", 0) < _owner.EXPECTED_EXISTING_MASTER_STATUSES["cancelled"]
    )
    if mature_tasks_deleted:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            ".taskmaster/tasks/tasks.json",
            {
                "min_master_task_count": _owner.EXPECTED_EXISTING_MASTER_COUNT,
                "min_back_task_count": _owner.EXPECTED_EXISTING_BACK_COUNT,
                "min_gameplay_task_count": _owner.EXPECTED_EXISTING_GAMEPLAY_COUNT,
                "min_status_counts": _owner.EXPECTED_EXISTING_MASTER_STATUSES,
                "reference_task_ids": list(_owner.INSPECTION_REFERENCE_TASK_IDS),
            },
            {
                "master_task_count": len(master_tasks),
                "back_task_count": len(back_list),
                "gameplay_task_count": len(gp_list),
                "status_counts": status_counts,
                "missing_reference_task_ids": missing_ref_ids,
            },
            ".taskmaster/tasks/tasks.json",
        ))
    if broken_ref_checks:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "inspection_reference_tasks",
            "all 7 reference tasks done in tasks.json with intact back/gameplay view joins",
            broken_ref_checks,
            ".taskmaster/tasks/tasks.json",
        ))
    return mature_tasks_deleted
