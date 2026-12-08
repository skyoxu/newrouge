"""Route governed gaps and deduplicate review-only task proposals."""

from __future__ import annotations

from typing import Any


def _route_ui_gap(m, root_path, selector, selection, inputs, semantic, result):
    governed_gap_routing: list[dict[str, Any]] = []
    proposed_governed_deltas = None
    if isinstance(inputs.gap_doc, dict):
        _, norm_slice, _ = selector
        def_paths, def_stages, gap_cats = _classify_slice_gap(m, root_path, inputs.gap_doc)
        if def_stages:
            _append_governed_gap(m,
                root_path, norm_slice, selection, result, def_paths, def_stages, gap_cats, governed_gap_routing,
            )
        accepted_operations = _build_slice_gap_operations(m, root_path, selection, inputs, semantic, result)
        if accepted_operations:
            proposed_governed_deltas = _proposed_slice_deltas(m, selection, norm_slice, accepted_operations)
    return governed_gap_routing, proposed_governed_deltas


def _classify_slice_gap(m, root_path, gap_doc):
    changed_paths = [m._norm_rel(str(p)) for p in (gap_doc.get("changed_paths") or []) if str(p).strip()]
    gap_cats = [str(c).strip().lower() for c in (gap_doc.get("gap_categories") or []) if str(c).strip()]
    def_stages: list[str] = []
    def_paths: list[str] = []
    for p in changed_paths:
        cls, stg = m.defect_routing._classify_path(p, root_path=root_path)
        if cls == "definition":
            def_paths.append(p)
            def_stages.append(stg)
    for cat in gap_cats:
        if cat != "pure_implementation":
            def_stages.append(m.defect_routing._GAP_CATEGORY_STAGE.get(cat, "4"))
    return def_paths, def_stages, gap_cats



def _append_governed_gap(m, root_path, norm_slice, selection, result, def_paths, def_stages, gap_cats, governed_gap_routing):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    owning_stage = m._earliest_stage(def_stages, default="4") or "4"
    return_stages.append(owning_stage)
    route_ref = (def_paths[0] if def_paths else None) or primary_binding_ref
    routed_diag = m._diag(
        m.codec.ReasonCode.CONFLICT,
        stage=m.codec.Stage.BUNDLE,
        entity_id=str(primary_tid or primary_flow_id or norm_slice),
        expected={"route_via_owning_stage": owning_stage, "return_stage": owning_stage},
        actual={"definition_paths": def_paths, "gap_categories": gap_cats, "owning_stage": owning_stage, "return_stage": owning_stage},
        resume_ref=route_ref,
    )
    all_diagnostics.append(routed_diag)
    governed_gap_routing.append(
        {
            "owning_stage": owning_stage,
            "return_stage": owning_stage,
            "recommended_command": m.defect_routing._OWNING_STAGE_COMMANDS.get(owning_stage),
            "affected_paths": def_paths,
            "gap_categories": sorted(set(gap_cats)),
            "resume_ref": route_ref,
            "diagnostic": routed_diag,
        }
    )
    blocked_items.append(
        m._make_item(
            item_id=f"governed-gap:stage-{owning_stage}",
            category="governed_gap",
            status="blocked",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=primary_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, [route_ref, *default_declaring_candidates]),
            summary=f"UI definition/contract/binding gap routed to owning stage {owning_stage}.",
            details={"owning_stage": owning_stage, "affected_paths": def_paths, "gap_categories": gap_cats},
        )
    )



def _proposed_slice_deltas(m, selection, norm_slice, accepted_operations):
    matched_plan_ids = selection.matched_plan_ids
    primary_flow_id = selection.primary_flow_id
    return {
        "schema_version": m.DELTA_CANDIDATE_SCHEMA,
        "compatible_with": ["b-route-task-preview", "b-route-task-compile"],
        "task_triplet_written": False,
        "permanent_ids_allocated": False,
        "mature_done_status_preserved": True,
        "plan_ids": list(matched_plan_ids),
        "target_slice": norm_slice,
        "target_flow_id": primary_flow_id,
        "operations": accepted_operations,
    }


def _build_slice_gap_operations(m, root_path, selection, inputs, semantic, result):
    gap_doc = inputs.gap_doc
    covered_flow_req_pairs = semantic.covered_flow_req_pairs
    raw_task_gaps = list(gap_doc.get("missing_ui_tasks") or [])
    accepted_operations: list[dict[str, Any]] = []
    batch_seen_rows: list[dict[str, Any]] = []
    batch_seen_pairs: set[tuple[str, str]] = set(covered_flow_req_pairs)

    for idx_g, tg in enumerate(raw_task_gaps):
        op_entry = _validate_slice_gap_operation(m,
            root_path, selection, inputs.gap_rel, semantic, result, idx_g, tg, batch_seen_rows, batch_seen_pairs,
        )
        if op_entry is None:
            continue
        accepted_operations.append(op_entry)
        batch_seen_rows.append({"id": None, "title": op_entry["title"], "summary": op_entry["summary"]})
        batch_seen_pairs.update((fid, rid) for fid in op_entry["flow_ids"] for rid in op_entry["requirement_ids"])
    return accepted_operations


def _validate_slice_gap_operation(
    m,
    root_path, selection, gap_rel, semantic, result, idx_g, tg, batch_seen_rows, batch_seen_pairs,
):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    all_existing_tasks = selection.all_existing_tasks
    committed_plan_req_ids = semantic.committed_plan_req_ids
    if not isinstance(tg, dict):
        return None
    action_s = str(tg.get("action") or "create").strip().lower()
    if tg.get("allocate_permanent_id") is True or (action_s == "create" and tg.get("task_id") is not None):
        # Already recorded in early_tamper_blocked.
        return None
    view_s = str(tg.get("view") or "gameplay").strip()
    if view_s not in ("back", "gameplay"):
        _report_invalid_delta_view(m, root_path, selection, result, gap_rel, idx_g, view_s)
        return None
    title = str(tg.get("title") or "").strip()
    g_flows = {str(x).strip() for x in (tg.get("flow_ids") or ([primary_flow_id] if primary_flow_id else [])) if str(x).strip()}
    g_reqs = {str(x).strip() for x in (tg.get("requirement_ids") or []) if str(x).strip()}
    # Reject uncommitted requirement_ids as 3B gap so emitted operations always satisfy Story 3.1 preview!
    uncommitted_reqs = sorted(g_reqs - committed_plan_req_ids) if committed_plan_req_ids else []
    if uncommitted_reqs:
        _report_uncommitted_delta_requirements(m, root_path, selection, result, idx_g, title, uncommitted_reqs)
        return None
    dup = m._is_synonymous_with_existing(
        title,
        g_flows,
        g_reqs,
        existing_tasks=[*all_existing_tasks, *batch_seen_rows],
        covered_flow_req_pairs=batch_seen_pairs,
    )
    if dup is not None:
        _report_duplicate_delta_task(m, root_path, selection, result, idx_g, title, dup)
        return None
    return {
        "action": "create",
        "task_id": None,
        "view": view_s,
        "title": title,
        "summary": str(tg.get("summary") or title or "Uncovered target-slice UI gap"),
        "flow_ids": sorted(g_flows),
        "requirement_ids": sorted(g_reqs),
        "part_kinds": list(tg.get("part_kinds") or ["csharp_adapter", "binding", "scene"]),
        "roles": list(tg.get("roles") or ["consumer"]),
        "rationale": str(tg.get("rationale") or "Uncovered target-slice UI gap routed via Story 3.1/3.2."),
    }



def _report_invalid_delta_view(m, root_path, selection, result, gap_rel, idx_g, view_s):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    return_stages.append("3C")
    v_diag = m._diag(
        m.codec.ReasonCode.INVALID_ENUM,
        stage=m.codec.Stage.CONTENT,
        entity_id=f"missing_ui_tasks[{idx_g}]",
        expected=["back", "gameplay"],
        actual={"view": view_s, "return_stage": "3C"},
        resume_ref=gap_rel or primary_binding_ref,
    )
    all_diagnostics.append(v_diag)
    blocked_items.append(
        m._make_item(
            item_id=f"blocked:invalid-delta-view:{idx_g + 1}",
            category="governed_gap_protection",
            status="blocked",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=primary_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, [gap_rel, *default_declaring_candidates]),
            summary=f"Invalid business view '{view_s}' in missing_ui_tasks[{idx_g}]; must be 'back' or 'gameplay'.",
            details={"view": view_s, "return_stage": "3C"},
        )
    )



def _report_uncommitted_delta_requirements(m, root_path, selection, result, idx_g, title, uncommitted_reqs):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    primary_plan_ref = selection.primary_plan_ref
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    return_stages.append("3B")
    u_diag = m._diag(
        m.codec.ReasonCode.UNRESOLVED_REFERENCE,
        stage=m.codec.Stage.CONTENT,
        entity_id=title or f"gap-{idx_g}",
        expected="requirement_ids committed in 3B plan before proposing 3C create task delta",
        actual={"uncommitted_requirement_ids": uncommitted_reqs, "return_stage": "3B"},
        resume_ref=primary_plan_ref or primary_binding_ref,
    )
    all_diagnostics.append(u_diag)
    blocked_items.append(
        m._make_item(
            item_id=f"blocked:uncommitted-req:{idx_g + 1}",
            category="governed_gap",
            status="blocked",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=primary_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, [primary_plan_ref, *default_declaring_candidates]),
            summary=f"Proposed UI task '{title}' references uncommitted requirement(s) {uncommitted_reqs}; route to 3B first.",
            details={"uncommitted_requirement_ids": uncommitted_reqs, "return_stage": "3B"},
        )
    )



def _report_duplicate_delta_task(m, root_path, selection, result, idx_g, title, dup):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    return_stages.append("3C")
    dup_diag = m._diag(
        m.codec.ReasonCode.CONFLICT,
        stage=m.codec.Stage.CONTENT,
        entity_id=title or f"gap-{idx_g}",
        expected={"synonymous_duplicate_task": False, "return_stage": "3C"},
        actual={"proposed_title": title, "duplicate_info": dup, "return_stage": "3C"},
        resume_ref=primary_binding_ref,
    )
    all_diagnostics.append(dup_diag)
    blocked_items.append(
        m._make_item(
            item_id=f"blocked:synonymous-task:{idx_g + 1}",
            category="synonymous_duplicate_task",
            status="blocked",
            binding_ref=primary_binding_ref,
            task_id=dup.get("existing_task_id") or primary_tid,
            flow_id=primary_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, default_declaring_candidates),
            summary=f"Rejected synonymous duplicate UI task '{title}': {dup['reason']}",
            details=dup,
        )
    )
