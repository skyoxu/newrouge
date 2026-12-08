"""Entrypoint parity resume evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_real_entrypoints as _real_entrypoints


def _inspect_prior_resume_outcome(_owner, resume_mod, root_path, tid):
    try:
        rc, payload = resume_mod.build_resume_payload(
            repo_root=root_path,
            task_id=str(tid),
            latest="",
            run_id="",
            recommendation_only=True,
        )
        b_rec = payload.get("b_route_recovery") if isinstance(payload.get("b_route_recovery"), dict) else None
        if isinstance(b_rec, dict):
            admitted = bool(b_rec.get("ok")) and bool(payload.get("execution_allowed", True))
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
                "resume",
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
                extra={"resume_exit_code": rc, "prior_run_found": True},
            )
    except FileNotFoundError:
        pass
    return None


def _eval_resume_entrypoint(
    _owner,
    root_path: Path,
    tid: int,
    *,
    operation: str | None,
) -> dict[str, Any]:
    """Evaluate real resume_task.build_resume_payload without ever copying cli_live."""
    import resume_task as resume_mod

    op_rec: dict[str, Any] | None = None
    if operation is not None:
        op_rec = _owner.ch6_recovery.evaluate_chapter6_recovery(
            root_path,
            tid,
            operation=operation,
            recommendation_only=True,
            consumer="resume_task",
            enforce_durable_stop_loss=False,
        )
        if not op_rec.get("ok"):
            is_leg = bool(op_rec.get("legacy_a_passthrough")) or op_rec.get("route") == "explicit_not_enabled_a"
            return _owner._entrypoint_record(
                "resume",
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
                extra={"resume_exit_code": 2, "prior_run_found": False},
            )

    prior_resume = _inspect_prior_resume_outcome(_owner, resume_mod, root_path, tid)
    if prior_resume is not None:
        return prior_resume
    return _real_entrypoints._recompute_entrypoint_recovery(_owner, 'resume', 'resume_task', 2, root_path, tid, operation, op_rec)
