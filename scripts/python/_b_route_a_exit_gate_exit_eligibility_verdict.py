"""Exit eligibility verdict."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_unmet_conditions import _describe_exit_operational_blockers
from _b_route_a_exit_gate_exit_unmet_conditions import _describe_exit_task_and_authority_blockers


def _select_exit_eligibility_verdict(
    _owner, diagnostics, prior_err, authority_missing_or_corrupt, pending_state_unknown, frozen_inv,
    default_b_enabled, recovery_check, reconsume_state, prior_doc, prior_ref, reconsume_stale,
    consumer_alignment_ok, active_a_count, unknown_count, pending_count, unmet_conditions,
):
    if reconsume_stale:
        eligibility_status = "stale"
        allowed = False
        reason_code = (
            prior_err["reason_code"]
            if prior_err is not None
            else _owner.codec.ReasonCode.INPUT_STALE.value
        )
    elif (
        authority_missing_or_corrupt
        or not frozen_inv["valid"]
        or pending_state_unknown
        or (active_a_count == 0 and unknown_count > 0)
    ):
        eligibility_status = "unknown"
        allowed = False
        reason_code = (
            diagnostics[0]["reason_code"]
            if diagnostics
            else _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value
        )
    elif (
        active_a_count > 0
        or unknown_count > 0
        or pending_count > 0
        or not default_b_enabled
        or not recovery_check["ok"]
        or not consumer_alignment_ok
    ):
        eligibility_status = "blocked"
        allowed = False
        if pending_count > 0 and active_a_count == 0:
            reason_code = _owner.codec.ReasonCode.PENDING.value
        else:
            reason_code = (
                diagnostics[0]["reason_code"]
                if diagnostics
                else _owner.codec.ReasonCode.CONFLICT.value
            )
    else:
        eligibility_status = "allowed"
        allowed = True
        reason_code = _owner.codec.ReasonCode.OK.value
        if prior_doc is not None:
            reconsume_state["verdict"] = "valid_reverified"

    if prior_doc is not None and not reconsume_stale and not allowed:
        eligibility_status = "stale"
        reconsume_state["verdict"] = "stale"
        reason_code = _owner.codec.ReasonCode.INPUT_STALE.value
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            _owner.codec.Stage.BUNDLE,
            "prior_a_exit_eligibility",
            "live eligibility remains allowed",
            {"live_status": "blocked_or_unknown", "unmet_count": len(unmet_conditions)},
            prior_ref,
        ))
    return eligibility_status, allowed, reason_code


def _resolve_exit_eligibility_conditions(
    _owner, diagnostics, prior_err, authority_missing_or_corrupt, pending_state_unknown,
    active_pending_ops, unresolved_legacy_journals, frozen_inv, governed_migrated_to_b,
    completed_with_proven_exit_closure, active_a_blocking_exit, unknown_or_unproven, default_b_enabled,
    recovery_check, reconsume_state, reconsume_stale, prior_doc, prior_ref, consumer_alignment_summary,
    consumer_alignment_ok,
):
    active_a_count, unknown_count, migrated_count, closure_count, pending_count, unmet_conditions, unresolved_legacy_journal_ids = _describe_exit_task_and_authority_blockers(
        _owner, authority_missing_or_corrupt, active_pending_ops, unresolved_legacy_journals, frozen_inv,
        governed_migrated_to_b, completed_with_proven_exit_closure, active_a_blocking_exit,
        unknown_or_unproven,
    )
    _describe_exit_operational_blockers(
        _owner, pending_state_unknown, active_pending_ops, default_b_enabled, recovery_check,
        consumer_alignment_summary, consumer_alignment_ok, pending_count, unmet_conditions,
        unresolved_legacy_journal_ids,
    )

    eligibility_status, allowed, reason_code = _select_exit_eligibility_verdict(
        _owner, diagnostics, prior_err, authority_missing_or_corrupt, pending_state_unknown, frozen_inv,
        default_b_enabled, recovery_check, reconsume_state, prior_doc, prior_ref, reconsume_stale,
        consumer_alignment_ok, active_a_count, unknown_count, pending_count, unmet_conditions,
    )
    return active_a_count, unknown_count, migrated_count, closure_count, pending_count, unmet_conditions, unresolved_legacy_journal_ids, eligibility_status, allowed, reason_code
