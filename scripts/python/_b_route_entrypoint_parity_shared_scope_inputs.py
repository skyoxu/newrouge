"""Entrypoint parity shared scope inputs."""

from __future__ import annotations


def _scan_shared_task_origins(_owner, root_path, tid, operation):
    cand_scopes = _owner.ch6_recovery._resolve_candidate_task_scopes(root_path, tid, operation) or set(
        _owner.op_scope.resource_scopes(task_ids=[tid])
    )
    origins_doc = _owner._safe_read_json(root_path / _owner.task_resolver.ORIGINS_PATH)
    fast_plan_ids: list[str] = []
    if isinstance(origins_doc, dict) and isinstance(origins_doc.get("tasks"), list):
        for row in origins_doc["tasks"]:
            if isinstance(row, dict) and str(row.get("task_id")) == str(tid):
                for pref in row.get("plan_refs") or []:
                    if isinstance(pref, dict) and pref.get("entity_id"):
                        fast_plan_ids.append(str(pref["entity_id"]))
    fast_plan_ids = sorted(set(fast_plan_ids))
    catalog_scope_ids: list[str] = []
    cat_doc = _owner._safe_read_json(root_path / _owner.records.CATALOG_PATH)
    if isinstance(cat_doc, dict) and fast_plan_ids:
        for sh in cat_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            sh_plans = {
                str(pr.get("entity_id"))
                for pr in (sh.get("plan_refs") or [])
                if isinstance(pr, dict) and pr.get("entity_id")
            }
            if sh_plans & set(fast_plan_ids) and sh.get("scope_id"):
                catalog_scope_ids.append(str(sh["scope_id"]))

    unresolved = _owner._scan_unresolved_relevant_pending_artifacts(
        root_path,
        scope_ids=sorted(set(cand_scopes) | set(catalog_scope_ids)),
        plan_ids=fast_plan_ids,
        task_id=tid,
    )
    return cand_scopes, fast_plan_ids, unresolved


def _reject_pending_shared_scopes(_owner, unresolved, tid, cand_scopes, fast_plan_ids):
    is_corrupt = any("corrupt" in str(u.get("kind") or "") for u in unresolved)
    rc_val = _owner.codec.ReasonCode.CONFLICT.value if is_corrupt else _owner.codec.ReasonCode.PENDING.value
    d = _owner._diag(
        _owner.codec.ReasonCode.CONFLICT if is_corrupt else _owner.codec.ReasonCode.PENDING,
        stage=_owner.codec.Stage.BUNDLE,
        entity_id=str(tid),
        expected="all relevant pending journals and candidates resolved before execution",
        actual={"unresolved": unresolved, "scope_ids": sorted(cand_scopes), "plan_ids": fast_plan_ids},
        resume_ref=unresolved[0]["path"],
    )
    return {
        "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
        "ok": False,
        "task_id": tid,
        "plan_ids": fast_plan_ids,
        "expected_union_scope_ids": sorted(cand_scopes),
        "locked_scope_ids": [],
        "union_scope_fully_locked": False,
        "marker_deletion_bypass_blocked": True,
        "unresolved_pending": unresolved,
        "reason_code": rc_val,
        "return_stage": "3C",
        "diagnostics": [d],
        **_owner.INVARIANT_FLAGS,
    }
