"""Entrypoint parity route evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_real_entrypoints as _real_entrypoints


def _inspect_route_command_failure(_owner, root_path, tid, operation, op_rec, rc, payload):
    rec_fb = op_rec or _owner.ch6_recovery.evaluate_chapter6_recovery(
        root_path,
        tid,
        operation=operation or "route",
        recommendation_only=True,
        consumer="chapter6_route",
        enforce_durable_stop_loss=False,
    )
    if not rec_fb.get("legacy_a_passthrough") and not rec_fb.get("ok"):
        return _owner._entrypoint_record(
            "route",
            route=str(rec_fb.get("route") or "blocked"),
            admitted=False,
            reason_code=rec_fb.get("reason_code"),
            blocked_by="b_route_chapter6_gate",
            return_stage=rec_fb.get("return_stage"),
            applicable_set_digest=rec_fb.get("applicable_set_digest"),
            input_set_digest=rec_fb.get("input_set_digest"),
            scope_ids=rec_fb.get("scope_ids") or [],
            live_flags=_owner._inspect_live_fabrication_and_self_done_flags(root_path, tid, rec_fb.get("gate_result")),
            route_required=rec_fb.get("route_required"),
            extra={"route_exit_code": rc, "prior_run_found": False},
        )
    if rec_fb.get("legacy_a_passthrough") and str(payload.get("blocked_by") or "") == "chapter5_readiness":
        # Pure explicit_not_enabled_a repo without legacy Chapter 5 readiness artifact:
        # evaluate B-route gate parity consistently as explicit_not_enabled_a passthrough.
        return _owner._entrypoint_record(
            "route",
            route="explicit_not_enabled_a",
            admitted=True,
            reason_code=_owner.codec.ReasonCode.OK.value,
            blocked_by=None,
            return_stage=None,
            applicable_set_digest=None,
            input_set_digest=None,
            scope_ids=[],
            live_flags={"self_done_required": False, "fabricated_manifest": False, "fabricated_business_api": False},
            extra={"route_exit_code": rc, "prior_run_found": False},
        )
    return _owner._entrypoint_record(
        "route",
        route="blocked",
        admitted=False,
        reason_code=str(payload.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value),
        blocked_by=str(payload.get("blocked_by") or "b_route_chapter6_gate"),
        return_stage=str(payload.get("return_stage") or "5"),
        applicable_set_digest=None,
        input_set_digest=None,
        scope_ids=[],
        extra={"route_exit_code": rc, "prior_run_found": True},
    )


def _inspect_prior_route_outcome(_owner, route_mod, root_path, tid, operation, op_rec):
    try:
        rc, payload = route_mod.route_chapter6(
            repo_root=root_path,
            task_id=str(tid),
            recommendation_only=True,
        )
        b_rec = payload.get("b_route_recovery") if isinstance(payload.get("b_route_recovery"), dict) else None
        if isinstance(b_rec, dict):
            admitted = (rc == 0) and bool(b_rec.get("ok")) and bool(payload.get("execution_allowed", True))
            route = str(b_rec.get("route") or "blocked")
            is_leg = bool(b_rec.get("legacy_a_passthrough")) or route == "explicit_not_enabled_a"
            reason_code = (
                _owner.codec.ReasonCode.OK.value
                if admitted
                else str(payload.get("reason_code") or b_rec.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value)
            )
            return_stage = None if admitted else (payload.get("return_stage") or b_rec.get("return_stage"))
            blocked_by = None if admitted else str(payload.get("blocked_by") or "b_route_chapter6_gate")
            return _owner._entrypoint_record(
                "route",
                route=route,
                admitted=admitted,
                reason_code=reason_code,
                blocked_by=blocked_by,
                return_stage=return_stage,
                applicable_set_digest=None if is_leg else b_rec.get("applicable_set_digest"),
                input_set_digest=None if is_leg else b_rec.get("input_set_digest"),
                scope_ids=[] if is_leg else (b_rec.get("scope_ids") or []),
                live_flags=_owner._inspect_live_fabrication_and_self_done_flags(root_path, tid, b_rec.get("gate_result")),
                route_required=b_rec.get("route_required"),
                extra={"route_exit_code": rc, "prior_run_found": True},
            )
        if rc != 0 or not payload.get("execution_allowed", True):
            return _inspect_route_command_failure(_owner, root_path, tid, operation, op_rec, rc, payload)
    except FileNotFoundError:
        pass
    return None


def _eval_route_entrypoint(
    _owner,
    root_path: Path,
    tid: int,
    *,
    operation: str | None,
) -> dict[str, Any]:
    """Evaluate real chapter6_route.route_chapter6 honoring rc != 0 without ever copying cli_live."""
    import chapter6_route as route_mod

    op_rec: dict[str, Any] | None = None
    if operation is not None:
        op_rec = _owner.ch6_recovery.evaluate_chapter6_recovery(
            root_path,
            tid,
            operation=operation,
            recommendation_only=True,
            consumer="chapter6_route",
            enforce_durable_stop_loss=False,
        )
        if not op_rec.get("ok"):
            is_leg = bool(op_rec.get("legacy_a_passthrough")) or op_rec.get("route") == "explicit_not_enabled_a"
            return _owner._entrypoint_record(
                "route",
                route=str(op_rec.get("route") or "blocked"),
                admitted=False,
                reason_code=op_rec.get("reason_code"),
                blocked_by="b_route_chapter6_gate",
                return_stage=op_rec.get("return_stage"),
                applicable_set_digest=None if is_leg else op_rec.get("applicable_set_digest"),
                input_set_digest=None if is_leg else op_rec.get("input_set_digest"),
                scope_ids=[] if is_leg else (op_rec.get("scope_ids") or []),
                live_flags=_owner._inspect_live_fabrication_and_self_done_flags(root_path, tid, op_rec.get("gate_result")),
                route_required=op_rec.get("route_required"),
                extra={"route_exit_code": 3, "prior_run_found": False},
            )

    prior_route = _inspect_prior_route_outcome(_owner, route_mod, root_path, tid, operation, op_rec)
    if prior_route is not None:
        return prior_route
    return _real_entrypoints._recompute_entrypoint_recovery(_owner, 'route', 'chapter6_route', 3, root_path, tid, operation, op_rec)
