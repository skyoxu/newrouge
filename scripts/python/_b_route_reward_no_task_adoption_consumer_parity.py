"""Consumer parity."""

from __future__ import annotations

from _b_route_reward_no_task_adoption_consumer_page_status import _verify_page_gate_status
from _b_route_reward_no_task_adoption_consumer_page_status import _verify_reward_observability_receipts
from _b_route_reward_no_task_adoption_consumer_projections import _read_reward_projections_and_pointer_status
from _b_route_reward_no_task_adoption_consumer_projections import _verify_reward_projection_identity
from pathlib import Path
from typing import Any


def _verify_reward_consumer_parity_and_locators(
    _owner, diagnostics, root, page_state, read_target_op_id, operation_id, flow_node, plan_id, g3c,
    read_out,
):
    cli_ctx = (read_out or {}).get("context") or {}
    cli_plan_ids = [
        ref.get("entity_id") for ref in (cli_ctx.get("plan_refs") or [])
        if isinstance(ref, dict) and type(ref.get("entity_id")) is str
    ]
    page_plan_ids = [
        row.get("entity_id") for row in ((g3c.get("evidence") or {}).get("valid_plans") or [])
        if isinstance(row, dict) and type(row.get("entity_id")) is str
    ]
    cli_resume_ref = cli_ctx.get("resume_ref")
    expected_resume_ref = f"docs/planning/b-route/commits/{read_target_op_id}.json"
    page_scope_receipts = {
        sc.get("receipt") for sc in ((page_state.get("catalog") or {}).get("scopes") or [])
        if isinstance(sc, dict) and plan_id in (sc.get("plan_ids") or [])
    }
    follow_up_aligned = (
        cli_resume_ref == expected_resume_ref
        and expected_resume_ref in page_scope_receipts
        and g3c.get("allowed") is True
        and (flow_node or {}).get("verification_destination") is not None
    )
    surfaces_agree = (
        plan_id in cli_plan_ids
        and plan_id in page_plan_ids
        and flow_node is not None
        and flow_node.get("plan_id") == plan_id
        and cli_ctx.get("operation_id") == read_target_op_id
        and follow_up_aligned
    )
    if not surfaces_agree:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "three_surface_parity",
            {"plan_id": plan_id, "operation_id": read_target_op_id, "resume_ref": expected_resume_ref},
            {"cli_plan_ids": cli_plan_ids, "page_plan_ids": page_plan_ids,
             "proj_flow_plan_id": (flow_node or {}).get("plan_id"),
             "cli_operation_id": cli_ctx.get("operation_id"),
             "cli_resume_ref": cli_resume_ref,
             "page_scope_receipts": sorted(r for r in page_scope_receipts if r)},
            None,
        ))

    locatable_evidence: dict[str, bool] = {}
    for rel in (
        *_owner._formal_paths_for(plan_id, operation_id),
        _owner.INCREMENTAL_GDD_PATH,
        _owner.REWARD_SOURCE_SET_PATH,
    ):
        locatable_evidence[rel] = _owner._safe_path(root, rel, allow_logs=False).is_file()
    if not all(locatable_evidence.values()):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.REFERENCE,
            "committed_evidence_refs",
            "all committed formal/source evidence refs locatable",
            locatable_evidence,
            None,
        ))
    return cli_ctx, cli_plan_ids, page_plan_ids, cli_resume_ref, page_scope_receipts, follow_up_aligned, surfaces_agree, locatable_evidence


def _summarize_reward_consumer_parity(
    _owner, start_len, diagnostics, proj, page_state, op_obs, retained_3b_obs, retained_3a_obs,
    canonical_pointers_untouched, logs_excluded, flow_node, actual_fstate, g3a, g3b, g3c, op_timing,
    isolated_obs_probe, cli_ctx, read_out, cli_plan_ids, page_plan_ids, cli_resume_ref,
    page_scope_receipts, follow_up_aligned, surfaces_agree, locatable_evidence,
):
    return {
        "ok": len(diagnostics) == start_len,
        "canonical_pointers_untouched": canonical_pointers_untouched,
        "logs_excluded_from_global_search": logs_excluded,
        "surfaces_agree": surfaces_agree,
        "follow_up_and_resume_ref_aligned": follow_up_aligned,
        "cli": {
            "operation_id": cli_ctx.get("operation_id"),
            "plan_ids": cli_plan_ids,
            "resume_ref": cli_resume_ref,
            "formal_adoption": (read_out or {}).get("formal_adoption"),
            "readiness": (read_out or {}).get("readiness"),
            "runtime_verified": (read_out or {}).get("runtime_verified"),
        },
        "planning_page": {
            "ok": page_state.get("ok"),
            "status": page_state.get("status"),
            "mode": page_state.get("mode"),
            "stage_3a_allowed": g3a.get("allowed"),
            "stage_3b_allowed": g3b.get("allowed"),
            "stage_3b_requires_tasks": g3b.get("requires_tasks"),
            "stage_3c_allowed": g3c.get("allowed"),
            "valid_plan_ids": page_plan_ids,
            "scope_receipts": sorted(r for r in page_scope_receipts if r),
            "ui_contract_only_not_godot_gameplay": page_state.get("ui_contract_only_not_godot_gameplay"),
            "runtime_verified": page_state.get("runtime_verified"),
        },
        "knowledge_projection": {
            "ok": proj.get("ok"),
            "status": proj.get("status"),
            "mode": proj.get("mode"),
            "flow_id": _owner.EXPECTED_FLOW_ID,
            "flow_planning_state": actual_fstate,
            "flow_implementation_state": (flow_node or {}).get("implementation_state"),
            "flow_runtime_state": (flow_node or {}).get("runtime_state"),
            "verification_destination": (flow_node or {}).get("verification_destination"),
            "original_locator": (flow_node or {}).get("original_locator"),
            "logs_excluded_from_global_search": logs_excluded,
        },
        "observability": {
            "operation_events": op_obs.get("event_count"),
            "operation_reuse_counts": (op_obs.get("reuse_breakdown") or {}).get("counts"),
            "billed_cost": op_timing.get("billed_cost"),
            "budget_is_billing": False,
            "speed_or_cost_gate_used": False,
            "isolated_stage_probe": isolated_obs_probe,
            "retained_3a_audit": (
                {
                    "run_id": _owner.RETAINED_3A_AUDIT_RUN_ID,
                    "events": retained_3a_obs.get("event_count"),
                    "observed_active_elapsed_seconds": (retained_3a_obs.get("timing_and_cost_summary") or {}).get("observed_active_elapsed_seconds"),
                    "observed_actual_dispatches": (retained_3a_obs.get("timing_and_cost_summary") or {}).get("observed_actual_dispatches"),
                    "billed_cost": (retained_3a_obs.get("timing_and_cost_summary") or {}).get("billed_cost"),
                }
                if retained_3a_obs is not None else None
            ),
            "retained_3b_mvg": (
                {
                    "run_id": _owner.RETAINED_3B_RUN_ID,
                    "events": retained_3b_obs.get("event_count"),
                    "observed_active_elapsed_seconds": (retained_3b_obs.get("timing_and_cost_summary") or {}).get("observed_active_elapsed_seconds"),
                    "observed_actual_dispatches": (retained_3b_obs.get("timing_and_cost_summary") or {}).get("observed_actual_dispatches"),
                    "billed_cost": (retained_3b_obs.get("timing_and_cost_summary") or {}).get("billed_cost"),
                }
                if retained_3b_obs is not None else None
            ),
        },
        "locatable_committed_evidence": locatable_evidence,
    }


def _verify_ac5_cli_page_observability_parity(_owner, root: Path, operation_id: str, read_target_op_id: str, plan_id: str, read_out: dict[str, Any] | None, strict_pre_3c: bool, binding_ref_count: int, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)

    proj, page_state, op_obs, retained_3b_obs, retained_3a_obs, canonical_pointers_untouched, logs_excluded = _read_reward_projections_and_pointer_status(
        _owner, diagnostics, root, read_target_op_id, operation_id,
    )

    flow_node, actual_fstate = _verify_reward_projection_identity(
        _owner, diagnostics, proj, logs_excluded, strict_pre_3c, binding_ref_count, plan_id,
    )

    # Planning Page parity
    g3a, g3b, g3c = _verify_page_gate_status(_owner, diagnostics, root, page_state, strict_pre_3c)

    # Observability parity + isolated synthetic observability probe (covers clean-clone CI without logs/)
    op_timing, isolated_obs_probe = _verify_reward_observability_receipts(
        _owner, diagnostics, op_obs, retained_3b_obs, retained_3a_obs,
    )

    # Cross-surface identity, resume_ref & follow-up responsibility agreement (CLI vs Page vs Projection)
    cli_ctx, cli_plan_ids, page_plan_ids, cli_resume_ref, page_scope_receipts, follow_up_aligned, surfaces_agree, locatable_evidence = _verify_reward_consumer_parity_and_locators(
        _owner, diagnostics, root, page_state, read_target_op_id, operation_id, flow_node, plan_id, g3c,
        read_out,
    )

    return _summarize_reward_consumer_parity(
        _owner, start_len, diagnostics, proj, page_state, op_obs, retained_3b_obs, retained_3a_obs,
        canonical_pointers_untouched, logs_excluded, flow_node, actual_fstate, g3a, g3b, g3c, op_timing,
        isolated_obs_probe, cli_ctx, read_out, cli_plan_ids, page_plan_ids, cli_resume_ref,
        page_scope_receipts, follow_up_aligned, surfaces_agree, locatable_evidence,
    )
