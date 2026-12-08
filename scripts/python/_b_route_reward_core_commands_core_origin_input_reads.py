"""Core origin input reads."""

from __future__ import annotations

def _read_core_chapter6_origin_inputs(_owner, diagnostics, root, plan_id):
    cat_doc = _owner._safe_read_json(root, _owner.task_resolver.CATALOG_PATH, diagnostics)
    pol_doc = _owner._safe_read_json(root, _owner.task_resolver.POLICY_PATH, diagnostics)
    orig_doc = _owner._safe_read_json(root, _owner.task_resolver.ORIGINS_PATH, diagnostics)
    master_doc = _owner._safe_read_json(root, _owner.task_resolver.TRIPLET["master"], diagnostics)

    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    binding_rel = f"docs/planning/b-route/bindings/{plan_id}/3.json"
    if isinstance(cat_doc, dict):
        for sh in cat_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            for pref in sh.get("plan_refs") or []:
                if (
                    isinstance(pref, dict)
                    and pref.get("entity_id") == plan_id
                    and type(pref.get("path")) is str
                ):
                    plan_rel = pref["path"]
                    break
            for bref in sh.get("binding_refs") or []:
                if (
                    isinstance(bref, dict)
                    and bref.get("entity_id") == plan_id
                    and type(bref.get("path")) is str
                ):
                    binding_rel = bref["path"]
                    break

    plan_doc = _owner._safe_read_json(root, plan_rel, diagnostics)
    binding_doc = _owner._safe_read_json(root, binding_rel, diagnostics)

    master_tasks = (
        ((master_doc.get("master") or {}).get("tasks") or [])
        if isinstance(master_doc, dict) and isinstance(master_doc.get("master"), dict)
        else []
    )
    in_master = any(
        isinstance(t, dict) and t.get("id") == _owner.EXPECTED_PRODUCER_TASK_ID
        for t in master_tasks
    )
    orig_row = next(
        (
            r for r in ((orig_doc or {}).get("tasks") or [])
            if isinstance(r, dict) and r.get("task_id") == _owner.EXPECTED_PRODUCER_TASK_ID
        ),
        None,
    ) if isinstance(orig_doc, dict) else None
    cat_row = next(
        (
            r for r in ((cat_doc or {}).get("task_index") or [])
            if isinstance(r, dict) and r.get("task_id") == _owner.EXPECTED_PRODUCER_TASK_ID
        ),
        None,
    ) if isinstance(cat_doc, dict) else None
    b_map_row = next(
        (
            m for m in ((binding_doc or {}).get("task_mappings") or [])
            if isinstance(m, dict) and m.get("task_id") == _owner.EXPECTED_PRODUCER_TASK_ID
        ),
        None,
    ) if isinstance(binding_doc, dict) else None
    return pol_doc, binding_rel, plan_doc, binding_doc, in_master, orig_row, cat_row, b_map_row
