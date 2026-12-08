"""Chapter6 recovery blocked recovery."""

from __future__ import annotations

from typing import Any


def _blocked_recovery_result(
    _owner, *, task_id: int | None, operation: str | None, consumer: str,
    recommendation_only: bool, route: str, reason_code: str, reason: str,
    return_stage: str | None, resume_ref: str | None, diagnostics: list[dict[str, Any]],
    started: float, durable_signals: dict[str, Any] | None, route_required: str | None,
    extra: dict[str, Any] | None,
) -> dict[str, Any]:
    elapsed = round(max(0.0, _owner.time.monotonic() - started), 6)
    resolved_route_required = route_required if route_required is not None else ("B" if route == "B" else None)
    payload: dict[str, Any] = {
        "schema_version": _owner.SCHEMA,
        "ok": False,
        "execution_allowed": False,
        "task_id": task_id,
        "operation": operation,
        "consumer": consumer,
        "recommendation_only": bool(recommendation_only),
        "route": route,
        "route_required": resolved_route_required,
        "legacy_a_passthrough": False,
        "reason_code": reason_code,
        "reason": reason,
        "return_stage": return_stage if return_stage in _owner.ch6_gate.STAGE_RANK else "5",
        "resume_ref": resume_ref or _owner._extract_resume_ref(diagnostics),
        "input_set_digest": None,
        "applicable_set_digest": None,
        "scope_ids": [],
        "plan_refs": [],
        "binding_refs": [],
        "requires_chapter6_reverification": False,
        "old_done_covers_new_obligations": False,
        "self_done_required": False,
        "post_edit_preserved": True,
        "stop_loss_active": False,
        "stop_loss_blocked_by": "",
        "stop_loss_reason": "",
        "durable_signals": durable_signals or {},
        "diagnostics": diagnostics,
        "metrics": {"active_elapsed_seconds": elapsed},
        **_owner.INVARIANT_FLAGS,
    }
    if extra:
        payload.update(extra)
    payload["runtime_verified"] = False
    payload["default_b_enabled"] = False
    return payload
