"""Entrypoint parity page payloads."""

from __future__ import annotations

from typing import Any


def _page_route_required(_owner, route_required, gate_result, recovery_result, route):
    return (
        route_required
        if route_required is not None
        else (
            (gate_result or {}).get("route_required")
            or (recovery_result or {}).get("route_required")
            or ("B" if route == "B" else None)
        )
    )


def _blocked_page_payload(
    _owner,
    *,
    started: float,
    action: str | None,
    task_id: int | None,
    mode: str,
    preview: bool,
    recommendation_only: bool,
    route: str,
    reason_code: str,
    reason: str,
    return_stage: str | None,
    diagnostics: list[dict[str, Any]],
    blocked_by: str,
    resume_ref: str | None,
    applicable_set_digest: str | None,
    input_set_digest: str | None,
    scope_ids: list[str] | None,
    ignored_cache_fields: list[str] | None,
    publication_pointers_preserved: bool,
    mutated_publication_pointers: list[str] | None,
    gate_result: dict[str, Any] | None,
    recovery_result: dict[str, Any] | None,
    defect_routing_result: dict[str, Any] | None,
    task_eligibility: dict[str, Any] | None,
    route_required: str | None,
) -> dict[str, Any]:
    pub_rc, blk, norm_stage, inv = _owner._normalize_public_reason(
        ok=False,
        route=route,
        reason_code=reason_code,
        return_stage=return_stage,
        blocked_by=blocked_by,
    )
    resolved_route_required = _page_route_required(_owner, route_required, gate_result, recovery_result, route)
    return {
        "schema_version": _owner.PAGE_TRIGGER_SCHEMA,
        "ok": False,
        "admitted": False,
        "action": action,
        "task_id": task_id,
        "mode": mode,
        "preview": preview,
        "recommendation_only": recommendation_only,
        "route": route,
        "route_required": resolved_route_required,
        "reason_code": pub_rc,
        "public_reason_code": pub_rc,
        "reason": reason,
        "blocked_by": blk,
        "return_stage": norm_stage,
        "resume_ref": resume_ref or _owner.ch6_recovery._extract_resume_ref(diagnostics),
        "applicable_set_digest": applicable_set_digest,
        "input_set_digest": input_set_digest,
        "scope_ids": sorted(set(scope_ids or [])),
        "readiness_invalidated": inv,
        "lease_acquired": False,
        "uses_global_writer_lock": False,
        "live_authority_enforced": True,
        "cache_authorization_rejected": True,
        "ignored_cache_fields": sorted(set(ignored_cache_fields or [])),
        "publication_pointers_preserved": publication_pointers_preserved,
        "mutated_publication_pointers": list(mutated_publication_pointers or []),
        "task_eligibility": task_eligibility,
        "gate_result": gate_result,
        "recovery_result": recovery_result,
        "defect_routing_result": defect_routing_result,
        "execution_result": None,
        "flow_completed": False,
        "self_done_required": False,
        "diagnostics": list(diagnostics),
        "metrics": {
            "active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6),
            "model_invocation_count": 0,
        },
        **_owner.INVARIANT_FLAGS,
    }
