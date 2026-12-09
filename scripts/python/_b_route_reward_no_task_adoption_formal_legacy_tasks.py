"""Formal legacy tasks."""

from __future__ import annotations

from typing import Any


def _verify_retained_legacy_task_status(_owner, diagnostics, root):
    tasks_doc, _, _ = _owner._safe_read_json(root, _owner.TASKS_MASTER_PATH, diagnostics)
    back_doc, _, _ = _owner._safe_read_json(root, _owner.TASKS_BACK_PATH, diagnostics)
    gameplay_doc, _, _ = _owner._safe_read_json(root, _owner.TASKS_GAMEPLAY_PATH, diagnostics)

    master_tasks: list[dict[str, _owner.Any]] = []
    if isinstance(tasks_doc, dict):
        raw_tasks = ((tasks_doc.get("master") or {}).get("tasks")) if isinstance(tasks_doc.get("master"), dict) else None
        if isinstance(raw_tasks, list):
            master_tasks = [t for t in raw_tasks if isinstance(t, dict)]

    back_rows = [r for r in back_doc if isinstance(r, dict)] if isinstance(back_doc, list) else []
    gameplay_rows = [r for r in gameplay_doc if isinstance(r, dict)] if isinstance(gameplay_doc, list) else []
    legacy_back = [
        r for r in back_rows
        if type(r.get("taskmaster_id")) is int and 1 <= r["taskmaster_id"] <= _owner.LEGACY_MASTER_TASK_COUNT
    ]
    legacy_gameplay = [
        r for r in gameplay_rows
        if type(r.get("taskmaster_id")) is int and 1 <= r["taskmaster_id"] <= _owner.LEGACY_MASTER_TASK_COUNT
    ]

    legacy_tasks = [t for t in master_tasks if type(t.get("id")) is int and 1 <= t["id"] <= _owner.LEGACY_MASTER_TASK_COUNT]
    post_legacy_tasks = [t for t in master_tasks if type(t.get("id")) is int and t["id"] > _owner.LEGACY_MASTER_TASK_COUNT]
    legacy_done = sum(1 for t in legacy_tasks if t.get("status") == "done")
    legacy_cancelled = sum(1 for t in legacy_tasks if t.get("status") == "cancelled")
    legacy_ids_set = {t["id"] for t in legacy_tasks}
    legacy_reward_statuses = {
        t["id"]: t.get("status") for t in legacy_tasks if t["id"] in _owner.LEGACY_REWARD_TASK_IDS
    }

    legacy_preserved = (
        len(legacy_tasks) == _owner.LEGACY_MASTER_TASK_COUNT
        and len(legacy_back) == _owner.LEGACY_BACK_TASK_COUNT
        and len(legacy_gameplay) == _owner.LEGACY_GAMEPLAY_TASK_COUNT
        and legacy_done == _owner.LEGACY_DONE_COUNT
        and legacy_cancelled == _owner.LEGACY_CANCELLED_COUNT
        and all(tid in legacy_ids_set and legacy_reward_statuses.get(tid) == "done" for tid in _owner.LEGACY_REWARD_TASK_IDS)
    )
    if not legacy_preserved:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.TASKS_MASTER_PATH,
            f"all legacy triplet tasks preserved ({_owner.LEGACY_MASTER_TASK_COUNT} master / {_owner.LEGACY_BACK_TASK_COUNT} back / {_owner.LEGACY_GAMEPLAY_TASK_COUNT} gameplay)",
            {"legacy_master": len(legacy_tasks), "legacy_back": len(legacy_back),
             "legacy_gameplay": len(legacy_gameplay), "done": legacy_done,
             "cancelled": legacy_cancelled, "reward_statuses": legacy_reward_statuses},
            _owner.TASKS_MASTER_PATH,
        ))
    return master_tasks, back_rows, gameplay_rows, post_legacy_tasks, legacy_preserved


def _verify_downstream_origin_and_binding_stage(
    _owner, diagnostics, plan_id, catalog_doc, origins_doc, strict_pre_3c, back_rows, gameplay_rows,
    post_legacy_tasks,
):
    origin_entries = (origins_doc.get("tasks") or []) if isinstance(origins_doc, dict) else []
    catalog_rev = catalog_doc.get("revision") if isinstance(catalog_doc, dict) else None
    binding_ref_count = sum(
        len(sh.get("binding_refs") or [])
        for sh in ((catalog_doc.get("scope_heads") or []) if isinstance(catalog_doc, dict) else [])
        if isinstance(sh, dict)
    )

    downstream_mode = "pre_3c_zero_change_tasks"
    if strict_pre_3c:
        if (
            len(post_legacy_tasks) != 0
            or len(back_rows) != _owner.LEGACY_BACK_TASK_COUNT
            or len(gameplay_rows) != _owner.LEGACY_GAMEPLAY_TASK_COUNT
            or len(origin_entries) != 0
            or catalog_rev != 1
            or binding_ref_count != 0
        ):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.ORIGINS_PATH,
                "strict pre-3C state (133/89/124 triplet, task_origins.tasks==[], catalog.revision==1, binding_refs==[])",
                {"post_legacy_task_count": len(post_legacy_tasks), "back_count": len(back_rows),
                 "gameplay_count": len(gameplay_rows), "origin_task_count": len(origin_entries),
                 "catalog_revision": catalog_rev, "binding_ref_count": binding_ref_count},
                _owner.ORIGINS_PATH,
            ))
    else:
        if post_legacy_tasks or origin_entries or (isinstance(catalog_rev, int) and catalog_rev > 1):
            downstream_mode = "post_adoption_governed_3c"
            governed_b_by_id: dict[int, dict[str, _owner.Any]] = {}
            for row in origin_entries:
                if not isinstance(row, dict):
                    continue
                tid = row.get("task_id")
                if (
                    type(tid) is int
                    and row.get("origin") in (None, "B")
                    and isinstance(row.get("plan_refs"), list)
                    and bool(row.get("plan_refs"))
                ):
                    governed_b_by_id[tid] = row
            ungoverned = []
            for t in post_legacy_tasks:
                tid = t["id"]
                orow = governed_b_by_id.get(tid)
                plan_refs_match = False
                if isinstance(orow, dict):
                    if orow.get("plan_id") == plan_id:
                        plan_refs_match = True
                    for pref in orow.get("plan_refs") or []:
                        if isinstance(pref, dict) and pref.get("entity_id") == plan_id:
                            plan_refs_match = True
                if not orow or not plan_refs_match:
                    ungoverned.append(tid)
            if ungoverned or (post_legacy_tasks and (not isinstance(catalog_rev, int) or catalog_rev <= 1)):
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    _owner.ORIGINS_PATH,
                    f"all id>{_owner.LEGACY_MASTER_TASK_COUNT} tasks governed as origin='B' under {plan_id} with catalog.revision>1",
                    {"ungoverned_task_ids": ungoverned, "catalog_revision": catalog_rev},
                    _owner.ORIGINS_PATH,
                ))
    return catalog_rev, binding_ref_count, downstream_mode
