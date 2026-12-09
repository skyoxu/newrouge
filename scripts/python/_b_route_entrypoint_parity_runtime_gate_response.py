"""Entrypoint parity runtime gate response."""

from __future__ import annotations


def _runtime_legacy_passthrough(_owner, mode, started):
    return {
        "schema_version": _owner.RUNTIME_GATE_SCHEMA,
        "ok": True,
        "admitted": True,
        "legacy_a_passthrough": True,
        "route": "explicit_not_enabled_a",
        "mode": mode,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "public_reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "explicit_not_enabled_a",
        "blocked_by": None,
        "return_stage": None,
        "gated_task_ids": [],
        "scope_ids": [],
        "per_task": [],
        "diagnostics": [],
        "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
        **_owner.INVARIANT_FLAGS,
    }


def _reject_empty_runtime_task_selection(_owner, mode, started):
    d = _owner._diag(
        _owner.codec.ReasonCode.CONFLICT,
        stage=_owner.codec.Stage.BUNDLE,
        entity_id="runtime_task_selection",
        expected="at least one governed Task ID for runtime verification under B governance",
        actual={"task_ids": [], "return_stage": "3C"},
        resume_ref=_owner.task_resolver.ORIGINS_PATH,
    )
    return {
        "schema_version": _owner.RUNTIME_GATE_SCHEMA,
        "ok": False,
        "admitted": False,
        "legacy_a_passthrough": False,
        "route": "blocked",
        "mode": mode,
        "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        "public_reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        "reason": "empty_runtime_task_selection_under_b_governance",
        "blocked_by": "b_route_chapter6_gate",
        "return_stage": "3C",
        "resume_ref": _owner.task_resolver.ORIGINS_PATH,
        "readiness_invalidated": True,
        "gated_task_ids": [],
        "scope_ids": [],
        "per_task": [],
        "diagnostics": [d],
        "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
        **_owner.INVARIANT_FLAGS,
    }


def _reject_runtime_task_decision(_owner, tid, decision, mode, gated_ids, union_scopes, per_task, started):
    return {
        "schema_version": _owner.RUNTIME_GATE_SCHEMA,
        "ok": False,
        "admitted": False,
        "legacy_a_passthrough": False,
        "route": decision["route"],
        "mode": mode,
        "task_id": tid,
        "reason_code": decision["public_reason_code"],
        "public_reason_code": decision["public_reason_code"],
        "reason": decision["reason"],
        "blocked_by": decision["blocked_by"] or "b_route_chapter6_gate",
        "return_stage": decision["return_stage"],
        "resume_ref": decision["resume_ref"],
        "applicable_set_digest": decision["applicable_set_digest"],
        "input_set_digest": decision["input_set_digest"],
        "readiness_invalidated": decision["readiness_invalidated"],
        "gated_task_ids": gated_ids,
        "scope_ids": sorted(union_scopes),
        "per_task": per_task,
        "diagnostics": decision["diagnostics"],
        "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
        **_owner.INVARIANT_FLAGS,
    }


def _admit_runtime_task_selection(_owner, per_task, gated_ids, has_b_markers, union_scopes, mode, started):
    is_legacy_passthrough = (len(gated_ids) == 0) and (not has_b_markers)
    return {
        "schema_version": _owner.RUNTIME_GATE_SCHEMA,
        "ok": True,
        "admitted": True,
        "legacy_a_passthrough": is_legacy_passthrough,
        "route": "B" if any(r["route"] == "B" for r in per_task) else ("A" if gated_ids else "explicit_not_enabled_a"),
        "mode": mode,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "public_reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "explicit_not_enabled_a" if is_legacy_passthrough else "admitted",
        "blocked_by": None,
        "return_stage": None,
        "resume_ref": None,
        "gated_task_ids": gated_ids,
        "scope_ids": sorted(union_scopes),
        "per_task": per_task,
        "diagnostics": [],
        "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
        **_owner.INVARIANT_FLAGS,
    }
