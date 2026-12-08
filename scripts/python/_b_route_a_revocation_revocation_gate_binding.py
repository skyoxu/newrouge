"""Revocation gate binding."""

from __future__ import annotations

from _b_route_a_revocation_revocation_gate_state import _verify_current_revocation_authority_digest
from _b_route_a_revocation_revocation_gate_state import _verify_no_new_pending_or_frozen_a_blockers
from pathlib import Path
from typing import Any


def _verify_prior_gate_binding_and_scope(
    _owner, request, gate_report, root, read_operation_id, require_scope_leases, _leases_already_held,
    _inflight_before_candidates, operation_id,
):
    gate_binding = request["gate_binding"]
    prior_ref = gate_binding.get("prior_eligibility_ref")
    if gate_report is None:
        gate_report = _owner._evaluate_live_a_exit_eligibility(
            root,
            prior_eligibility=(prior_ref if read_operation_id is None else None),
            require_scope_leases=require_scope_leases,
            _leases_already_held=_leases_already_held,
            _inflight_before_candidates=_inflight_before_candidates,
        )

    if gate_report.get("lock_contended"):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "uncontended shared business scope leases at Story 5.10 apply boundary",
            "busy scope",
            entity_id=operation_id,
            resume_ref=_owner.op_scope.STORE,
        )
    if require_scope_leases and not gate_report.get("scope_leases_acquired"):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "acquired shared business scope leases at Story 5.10 apply boundary",
            gate_report.get("reason_code"),
            entity_id=operation_id,
            resume_ref=_owner.op_scope.STORE,
        )
    return gate_binding, prior_ref, gate_report


def _reconsume_under_revocation_scope(_owner, gate_binding, prior_ref, gate_report, operation_id):
    status = gate_report.get("eligibility_status")
    if status == "stale":
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            "fresh live Story 5.9 eligibility_status=='allowed'",
            {"eligibility_status": status, "drifted_fields": (gate_report.get("reconsume") or {}).get("drifted_fields")},
            entity_id=operation_id,
            resume_ref=prior_ref or _owner.POLICY_PATH,
        )
    _owner._require(
        status == "allowed" and gate_report.get("allowed") is True,
        "live Story 5.9 eligibility_status=='allowed'",
        {
            "eligibility_status": status,
            "reason_code": gate_report.get("reason_code"),
            "unmet_conditions": gate_report.get("unmet_conditions"),
        },
        _owner.codec.ReasonCode.CONFLICT if status == "blocked" else _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    _owner._require(
        gate_report.get("authority_digest") == gate_binding["authority_digest"],
        gate_binding["authority_digest"],
        gate_report.get("authority_digest"),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    return gate_report


def _verify_live_gate_for_revocation(_owner, root: Path, *, operation_id: str, request: dict[str, Any], read_operation_id: str | None, gate_report: dict[str, Any] | None, require_scope_leases: bool, _leases_already_held: bool, _inflight_before_candidates: dict[str, bytes] | None) -> dict[str, Any]:
    """Re-verify Story 5.9 A-exit eligibility gate in real time under shared scope leases."""
    gate_binding, prior_ref, gate_report = _verify_prior_gate_binding_and_scope(
        _owner, request, gate_report, root, read_operation_id, require_scope_leases,
        _leases_already_held, _inflight_before_candidates, operation_id,
    )

    if read_operation_id is None:
        return _reconsume_under_revocation_scope(_owner, gate_binding, prior_ref, gate_report, operation_id)

    # During reserve / commit_context, our own in-flight operation_id is in pending.json.
    # Every other 5.9 prerequisite MUST still be strictly satisfied with zero unrelated pending ops.
    _verify_no_new_pending_or_frozen_a_blockers(_owner, gate_report, read_operation_id, operation_id)
    return _verify_current_revocation_authority_digest(
        _owner, gate_binding, gate_report, root, read_operation_id, operation_id,
    )
