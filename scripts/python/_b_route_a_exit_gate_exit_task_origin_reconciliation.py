"""Exit task origin reconciliation."""

from __future__ import annotations

def _reconcile_exit_origin_authorities(
    _owner, diagnostics, authority_missing_or_corrupt, cat_doc, orig_doc, back_by_id, gameplay_by_id,
    origins_by_id, duplicate_origin_ids, catalog_task_index_by_id, duplicate_catalog_task_ids,
    expected_from_bindings,
):
    three_way_mismatch_reasons: dict[int, list[str]] = {}
    if orig_doc is not None and cat_doc is not None:
        for tid in sorted(set(origins_by_id) | set(catalog_task_index_by_id) | set(expected_from_bindings)):
            t_reasons: list[str] = []
            if tid in duplicate_origin_ids:
                t_reasons.append("duplicate_task_id_in_origins")
            if tid in duplicate_catalog_task_ids:
                t_reasons.append("duplicate_task_id_in_catalog_task_index")
            if tid not in origins_by_id:
                t_reasons.append("missing_from_origins_tasks")
            if tid not in catalog_task_index_by_id:
                t_reasons.append("missing_from_catalog_task_index")
            if tid not in expected_from_bindings:
                t_reasons.append("missing_from_active_binding_task_mappings")
            else:
                exp_plans = expected_from_bindings[tid]["plan_pairs"]
                exp_binds = expected_from_bindings[tid]["binding_pairs"]
                if tid in origins_by_id:
                    o_row = origins_by_id[tid]
                    o_plans = {(r.get("path"), r.get("digest")) for r in (o_row.get("plan_refs") or []) if isinstance(r, dict)}
                    o_binds = {(r.get("path"), r.get("digest")) for r in (o_row.get("binding_refs") or []) if isinstance(r, dict)}
                    if o_plans != exp_plans:
                        t_reasons.append("origins_plan_refs_mismatch")
                    if o_binds != exp_binds:
                        t_reasons.append("origins_binding_refs_mismatch")
                if tid in catalog_task_index_by_id:
                    c_row = catalog_task_index_by_id[tid]
                    c_plans = {(r.get("path"), r.get("digest")) for r in (c_row.get("plan_refs") or []) if isinstance(r, dict)}
                    c_binds = {(r.get("path"), r.get("digest")) for r in (c_row.get("binding_refs") or []) if isinstance(r, dict)}
                    if c_plans != exp_plans:
                        t_reasons.append("catalog_task_index_plan_refs_mismatch")
                    if c_binds != exp_binds:
                        t_reasons.append("catalog_task_index_binding_refs_mismatch")
                for bpath, mapping in expected_from_bindings[tid]["mappings"]:
                    vrefs = mapping.get("view_refs")
                    if not isinstance(vrefs, list) or not vrefs:
                        t_reasons.append(f"empty_view_refs:{bpath}")
                    else:
                        seen_views: set[str] = set()
                        for vr in vrefs:
                            vname = vr.get("view") if isinstance(vr, dict) else None
                            bid = vr.get("business_id") if isinstance(vr, dict) else None
                            if vname not in ("back", "gameplay") or type(bid) is not str:
                                t_reasons.append(f"invalid_view_ref:{bpath}")
                                continue
                            if vname in seen_views:
                                t_reasons.append(f"duplicate_view_ref:{bpath}:{vname}")
                            seen_views.add(vname)
                            view_rows = back_by_id.get(tid, []) if vname == "back" else gameplay_by_id.get(tid, [])
                            if not any(r.get("id") == bid and r.get("taskmaster_id") == tid for r in view_rows):
                                t_reasons.append(f"unresolved_view_ref:{bpath}:{vname}:{bid}")
            if t_reasons:
                authority_missing_or_corrupt = True
                three_way_mismatch_reasons[tid] = t_reasons
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.MAPPING_MISMATCH,
                    _owner.codec.Stage.BUNDLE,
                    f"task:{tid}",
                    "3-way consistent origins.tasks <-> catalog.task_index <-> active binding.task_mappings with valid view_refs",
                    t_reasons,
                    _owner.CATALOG_PATH,
                ))
    return authority_missing_or_corrupt, three_way_mismatch_reasons
