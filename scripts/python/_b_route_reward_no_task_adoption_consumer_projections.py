"""Consumer projections."""

from __future__ import annotations

def _read_reward_projections_and_pointer_status(_owner, diagnostics, root, read_target_op_id, operation_id):
    pointers_before = _owner.planning_page.snapshot_pointers(root)
    proj = _owner.projection.build_b_route_knowledge_projection(
        root, mode="workspace_preview", flow_id=_owner.EXPECTED_FLOW_ID, compute_impact=False
    )
    has_3b_handoff = _owner._safe_path(root, _owner.RETAINED_3B_HANDOFF, allow_logs=True).is_file()
    page_state = _owner.planning_page.inspect_planning_page_state(
        root,
        mode="workspace_preview",
        flow_id=_owner.EXPECTED_FLOW_ID,
        run_id=_owner.RETAINED_3B_RUN_ID if has_3b_handoff else None,
        operation_id=read_target_op_id,
        _projection=proj,
    )
    op_obs = _owner.observability.build_b_route_observability_report(root, operation_id=operation_id)

    retained_3b_obs = None
    retained_3a_obs = None
    if has_3b_handoff:
        retained_3b_obs = _owner.observability.build_b_route_observability_report(root, run_id=_owner.RETAINED_3B_RUN_ID)
    if _owner._safe_path(root, _owner.RETAINED_3A_AUDIT_REPORT, allow_logs=True).is_file():
        retained_3a_obs = _owner.observability.build_b_route_observability_report(root, run_id=_owner.RETAINED_3A_AUDIT_RUN_ID)

    pointers_after = _owner.planning_page.snapshot_pointers(root)
    canonical_pointers_untouched = pointers_before == pointers_after
    if not canonical_pointers_untouched:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.TARGET,
            "knowledge_canonical_pointers",
            pointers_before,
            pointers_after,
            None,
        ))

    # Knowledge Projection parity & logs exclusion boundary
    kb = proj.get("knowledge_boundary") or {}
    logs_excluded = kb.get("logs_excluded_from_global_search") is True
    if not logs_excluded:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "knowledge_boundary",
            "logs_excluded_from_global_search == True",
            kb,
            "knowledge/policies/source-exclusions.v1.json",
        ))
    return proj, page_state, op_obs, retained_3b_obs, retained_3a_obs, canonical_pointers_untouched, logs_excluded


def _verify_reward_projection_identity(
    _owner, diagnostics, proj, logs_excluded, strict_pre_3c, binding_ref_count, plan_id,
):
    flow_nodes = [
        n for n in ((proj.get("layers") or {}).get("flows") or [])
        if isinstance(n, dict) and n.get("id") == _owner.EXPECTED_FLOW_ID
    ]
    flow_node = flow_nodes[0] if flow_nodes else None
    actual_fstate = (flow_node or {}).get("planning_state")
    if strict_pre_3c or binding_ref_count == 0:
        fstate_ok = actual_fstate == "3b_adopted_awaiting_3c"
    else:
        fstate_ok = actual_fstate in _owner._GOVERNED_DOWNSTREAM_FLOW_STATES

    proj_ok = (
        proj.get("ok") is True
        and proj.get("target_found") is True
        and (proj.get("catalog") or {}).get("status") == "valid"
        and proj.get("runtime_verified") is False
        and (not strict_pre_3c or proj.get("default_b_enabled") is False)
        and logs_excluded
        and flow_node is not None
        and flow_node.get("plan_id") == plan_id
        and fstate_ok
    )
    if not proj_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "knowledge_projection",
            f"ok=True, valid catalog, logs excluded, flow {_owner.EXPECTED_FLOW_ID} under {plan_id} in valid governed state",
            {"ok": proj.get("ok"), "status": proj.get("status"), "target_found": proj.get("target_found"),
             "catalog_status": (proj.get("catalog") or {}).get("status"),
             "logs_excluded_from_global_search": logs_excluded,
             "flow_planning_state": actual_fstate,
             "issues_count": len(proj.get("issues") or [])},
            _owner.CATALOG_PATH,
        ))
    return flow_node, actual_fstate
