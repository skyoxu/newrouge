"""Revocation gate state."""

from __future__ import annotations

def _verify_no_new_pending_or_frozen_a_blockers(_owner, gate_report, read_operation_id, operation_id):
    pending_info = gate_report.get("pending_operations") or {}
    active_ops = list(pending_info.get("active_b_route_operations") or [])
    unrelated_ops = [op for op in active_ops if op.get("operation_id") != read_operation_id]
    legacy_journals = list(pending_info.get("unresolved_legacy_journals") or [])
    counts = gate_report.get("counts") or {}
    rec_ok = bool((gate_report.get("recovery_and_migration_proofs") or {}).get("ok"))
    align_ok = bool((gate_report.get("consumer_alignment") or {}).get("ok"))
    if (
        pending_info.get("pending_state_unknown")
        or unrelated_ops
        or legacy_journals
        or counts.get("active_a_count", 1) != 0
        or counts.get("unknown_count", 1) != 0
        or not gate_report.get("default_b_enabled")
        or not rec_ok
        or not align_ok
    ):
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            "live Story 5.9 prerequisites still satisfied except own in-flight revocation op",
            {
                "eligibility_status": gate_report.get("eligibility_status"),
                "active_a_count": counts.get("active_a_count"),
                "unknown_count": counts.get("unknown_count"),
                "unrelated_pending_ops": [op.get("operation_id") for op in unrelated_ops],
                "unresolved_legacy_journals": len(legacy_journals),
                "default_b_enabled": gate_report.get("default_b_enabled"),
                "recovery_ok": rec_ok,
                "consumer_alignment_ok": align_ok,
            },
            entity_id=operation_id,
            resume_ref=_owner.POLICY_PATH,
        )


def _verify_current_revocation_authority_digest(
    _owner, gate_binding, gate_report, root, read_operation_id, operation_id,
):
    live_map = gate_report.get("authority_digest_map")
    if not isinstance(live_map, dict):
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            "complete authority_digest_map during in-flight revocation verification",
            live_map,
            entity_id=operation_id,
            resume_ref=_owner.POLICY_PATH,
        )
    prior_ops = [op for op in _owner.journal.operation_inventory(root) if op["operation_id"] != read_operation_id]
    if not prior_ops:
        prior_pending_raw_digest: str | None = None
    else:
        prior_pending_doc = {
            "schema_version": _owner.journal.PENDING_SCHEMA,
            "operations": [_owner.journal._operation_index_row(v) for v in prior_ops],
        }
        prior_pending_raw_digest = _owner.codec.raw_digest(_owner.projection.serialized(prior_pending_doc))
    prior_active_op_state_digest = _owner.codec.canonical_digest({
        "pending_index_raw_digest": prior_pending_raw_digest,
        "pending_state_unknown": False,
        "active_pending_ops": [],
        "unresolved_legacy_journals": [],
    })
    reconstructed_dg = _owner.codec.canonical_digest({
        **_owner._authority_map_without_pending(live_map),
        "active_operation_state_digest": prior_active_op_state_digest,
    })
    _owner._require(
        reconstructed_dg == gate_binding["authority_digest"],
        gate_binding["authority_digest"],
        reconstructed_dg,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    return gate_report
