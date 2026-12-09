"""Entrypoint parity page decision."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_live_decision as _live_decision


def _resolve_page_execution_inputs(
    _owner,
    root_path,
    request,
    tid,
    operation,
    started,
    action,
    mode,
    preview,
    recommendation_only,
    ignored_cache_fields,
):
    before_pointers = _owner._snapshot_publication_pointers(root_path)
    run_dir, run_dir_diag = _owner._resolve_optional_run_dir(
        root_path,
        task_id=tid,
        latest=request.get("latest"),
        run_id=request.get("run_id"),
    )
    if run_dir_diag is not None:
        return None, _owner._blocked_page_payload(
            started=started,
            action=action,
            task_id=tid,
            mode=mode,
            preview=preview,
            recommendation_only=recommendation_only,
            route="blocked",
            reason_code=run_dir_diag["reason_code"],
            reason="invalid_run_reference",
            return_stage="5",
            diagnostics=[run_dir_diag],
            ignored_cache_fields=ignored_cache_fields,
        )

    effective_operation = operation or _owner._PAGE_ACTION_TO_OPERATION.get(action, "implement")
    enforce_stop_loss = action in {"execute", "resume", "route"}
    should_acquire_lease = (
        action in {"execute", "resume", "route"}
        and (not preview)
        and (not recommendation_only)
    )
    return (before_pointers, run_dir, effective_operation, enforce_stop_loss, should_acquire_lease), None


def _evaluate_page_before_lease(
    _owner,
    root_path,
    tid,
    effective_operation,
    run_dir,
    action,
    recommendation_only,
    enforce_stop_loss,
):
    decision = _owner._evaluate_unified_live_decision(
        root_path,
        tid,
        operation=effective_operation,
        run_dir=run_dir,
        consumer=f"page:{action}",
        recommendation_only=recommendation_only,
        enforce_durable_stop_loss=enforce_stop_loss,
    )

    defect_res: dict[str, Any] | None = None
    if action in {"execute", "resume", "route"} and not decision.get("legacy_a_passthrough"):
        defect_res = _owner._resolve_defect_routing_for_page(
            root_path,
            tid,
            run_dir=run_dir,
            recovery_result=decision.get("recovery_result"),
        )
    return decision, defect_res


def _is_defect_blocked(_owner, dres: dict[str, Any] | None, rec_ok: bool) -> bool:
    if not isinstance(dres, dict):
        return False
    if dres.get("defect_class") == "disguised_definition_change":
        return True
    if rec_ok and dres.get("local_repair_allowed") is False:
        return True
    return False


def _page_admission_block(
    _owner,
    decision,
    defect_res,
    started,
    action,
    tid,
    mode,
    preview,
    recommendation_only,
    ignored_cache_fields,
    handle=None,
):
    if _is_defect_blocked(_owner, defect_res, bool(decision.get("ok"))):
        assert isinstance(defect_res, dict)
        return _owner._blocked_page_payload(
            started=started,
            action=action,
            task_id=tid,
            mode=mode,
            preview=preview,
            recommendation_only=recommendation_only,
            route=decision["route"],
            reason_code=str(defect_res.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value),
            reason=str(defect_res.get("reason") or "disguised_definition_change"),
            return_stage=str(defect_res.get("return_stage") or "5"),
            diagnostics=list(defect_res.get("diagnostics") or []),
            blocked_by="b_route_defect_routing",
            resume_ref=defect_res.get("resume_ref"),
            applicable_set_digest=decision["applicable_set_digest"],
            input_set_digest=decision["input_set_digest"],
            scope_ids=list(handle.scope_ids) if handle is not None else decision["scope_ids"],
            ignored_cache_fields=ignored_cache_fields,
            gate_result=decision["gate_result"],
            recovery_result=decision["recovery_result"],
            defect_routing_result=defect_res,
            task_eligibility=decision["task_eligibility"],
        )

    if not decision["ok"]:
        return _owner._blocked_page_payload(
            started=started,
            action=action,
            task_id=tid,
            mode=mode,
            preview=preview,
            recommendation_only=recommendation_only,
            route=decision["route"],
            reason_code=decision["reason_code"],
            reason=decision["reason"],
            return_stage=decision["return_stage"],
            diagnostics=decision["diagnostics"],
            blocked_by=decision["blocked_by"] or "b_route_chapter6_gate",
            resume_ref=decision["resume_ref"],
            applicable_set_digest=decision["applicable_set_digest"],
            input_set_digest=decision["input_set_digest"],
            scope_ids=list(handle.scope_ids) if handle is not None else decision["scope_ids"],
            ignored_cache_fields=ignored_cache_fields,
            gate_result=decision["gate_result"],
            recovery_result=decision["recovery_result"],
            defect_routing_result=defect_res,
            task_eligibility=decision["task_eligibility"],
        )
    return None


def _evaluate_unified_live_decision(
    _owner,
    root_path: Path,
    tid: int,
    *,
    operation: str | None,
    run_dir: Path | None,
    consumer: str,
    recommendation_only: bool,
    enforce_durable_stop_loss: bool,
) -> dict[str, Any]:
    """Run live Story 3.9 recovery (which invokes live Story 3.8 gate + pending + eligibility) once."""
    rec_res = _owner.ch6_recovery.evaluate_chapter6_recovery(
        root_path,
        tid,
        run_dir=run_dir,
        operation=operation or "implement",
        recommendation_only=recommendation_only,
        consumer=consumer,
        enforce_durable_stop_loss=enforce_durable_stop_loss,
    )
    gate_res = rec_res.get("gate_result") if isinstance(rec_res.get("gate_result"), dict) else None
    route = str(rec_res.get("route") or (gate_res or {}).get("route") or "blocked")
    route_required = (
        (gate_res or {}).get("route_required")
        or rec_res.get("route_required")
        or ("B" if route == "B" else None)
    )

    if not rec_res.get("ok"):
        return _live_decision._blocked_live_recovery(_owner, rec_res, gate_res, route, route_required)
    if rec_res.get("legacy_a_passthrough") or route == "explicit_not_enabled_a":
        return _live_decision._legacy_live_recovery(_owner, rec_res, gate_res)
    eligibility = _owner._check_live_transitive_task_eligibility(root_path, tid, gate_res=gate_res)
    if not eligibility.get("ok"):
        return _live_decision._blocked_live_eligibility(_owner, eligibility, rec_res, gate_res, route, route_required)
    return {
        "ok": True,
        "admitted": True,
        "route": route,
        "route_required": route_required,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "public_reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": str((gate_res or {}).get("reason") or rec_res.get("reason") or "admitted"),
        "blocked_by": None,
        "return_stage": None,
        "resume_ref": None,
        "applicable_set_digest": (gate_res or {}).get("applicable_set_digest")
        or rec_res.get("applicable_set_digest"),
        "input_set_digest": (gate_res or {}).get("input_set_digest") or rec_res.get("input_set_digest"),
        "scope_ids": sorted(set((gate_res or {}).get("scope_ids") or rec_res.get("scope_ids") or [])),
        "readiness_invalidated": False,
        "legacy_a_passthrough": False,
        "diagnostics": [],
        "gate_result": gate_res,
        "recovery_result": rec_res,
        "task_eligibility": eligibility,
    }
