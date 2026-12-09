"""Entrypoint parity page lease."""

from __future__ import annotations

from typing import Any
import _b_route_entrypoint_parity_page_decision as _page_decision


def _recheck_page_admission_under_lease(
    _owner,
    handle,
    root_path,
    tid,
    effective_operation,
    run_dir,
    action,
    recommendation_only,
    enforce_stop_loss,
    started,
    mode,
    preview,
    ignored_cache_fields,
):
    under_lease = _owner._evaluate_unified_live_decision(
        root_path,
        tid,
        operation=effective_operation,
        run_dir=run_dir,
        consumer=f"page:{action}",
        recommendation_only=recommendation_only,
        enforce_durable_stop_loss=enforce_stop_loss,
    )
    under_defect: dict[str, Any] | None = None
    if not under_lease.get("legacy_a_passthrough"):
        under_defect = _owner._resolve_defect_routing_for_page(
            root_path,
            tid,
            run_dir=run_dir,
            recovery_result=under_lease.get("recovery_result"),
        )
    rejection = _page_decision._page_admission_block(_owner,
        under_lease, under_defect, started, action, tid, mode, preview,
        recommendation_only, ignored_cache_fields, handle,
    )
    if rejection is not None:
        return None, rejection
    return (under_lease, under_defect), None


def _execute_page_under_lease(
    _owner,
    root_path,
    tid,
    effective_operation,
    run_dir,
    action,
    recommendation_only,
    enforce_stop_loss,
    started,
    mode,
    preview,
    ignored_cache_fields,
    execute_runner,
    request,
    decision,
    defect_res,
):
    try:
        with _owner.acquire_chapter6_gate_lease(
            root_path,
            tid,
            operation=effective_operation,
            consumer=f"page:{action}",
        ) as handle:
            live, rejection = _recheck_page_admission_under_lease(_owner,
                handle, root_path, tid, effective_operation, run_dir, action, recommendation_only,
                enforce_stop_loss, started, mode, preview, ignored_cache_fields,
            )
            if rejection is not None:
                return None, rejection
            decision, defect_res = live
            locked_scope_ids, execution_result = _run_admitted_page_execution(_owner,
                handle, decision, execute_runner, request, action, tid, mode, preview, recommendation_only,
            )
            return (decision, defect_res, locked_scope_ids, execution_result), None
    except _owner.ch6_gate.Chapter6GateBlockedError as err:
        gr = err.gate_result
        return None, _owner._blocked_page_payload(
            started=started,
            action=action,
            task_id=tid,
            mode=mode,
            preview=preview,
            recommendation_only=recommendation_only,
            route=str(gr.get("route") or "blocked"),
            reason_code=str(gr.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value),
            reason=str(gr.get("reason") or "lease_or_gate_blocked"),
            return_stage=gr.get("return_stage") or "5",
            diagnostics=list(gr.get("diagnostics") or []),
            applicable_set_digest=gr.get("applicable_set_digest"),
            input_set_digest=gr.get("input_set_digest"),
            scope_ids=list(gr.get("scope_ids") or []),
            ignored_cache_fields=ignored_cache_fields,
            gate_result=gr,
            recovery_result=decision["recovery_result"],
            defect_routing_result=defect_res,
            task_eligibility=decision["task_eligibility"],
        )


def _run_admitted_page_execution(
    _owner,
    handle,
    decision,
    execute_runner,
    request,
    action,
    tid,
    mode,
    preview,
    recommendation_only,
):
    locked_scope_ids = sorted(set(handle.scope_ids))
    if execute_runner is not None:
        execution_result = execute_runner(
            {
                "action": action,
                "task_id": tid,
                "mode": mode,
                "preview": preview,
                "recommendation_only": recommendation_only,
                "delivery_profile": request.get("delivery_profile"),
                "godot_bin": request.get("godot_bin"),
                "input_set_digest": decision["input_set_digest"],
                "applicable_set_digest": decision["applicable_set_digest"],
                "scope_ids": locked_scope_ids,
            },
            handle,
        )
    else:
        execution_result = {
            "status": f"admitted_ready_to_{action}",
            "task_id": tid,
            "action": action,
            "mode": mode,
            "scope_ids": locked_scope_ids,
            "input_set_digest": decision["input_set_digest"],
            "applicable_set_digest": decision["applicable_set_digest"],
            **_owner.INVARIANT_FLAGS,
        }
    return locked_scope_ids, execution_result
