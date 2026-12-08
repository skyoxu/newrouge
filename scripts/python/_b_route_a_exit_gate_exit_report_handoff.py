"""Exit report handoff."""

from __future__ import annotations

def _build_exit_eligibility_handoff(
    _owner, pol_doc, active_pending_ops, active_a_blocking_exit, unknown_or_unproven, switch_boundary,
    default_b_enabled, unmet_conditions, unresolved_legacy_journal_ids, allowed, scope_leases_acquired,
):
    bounded_live_a_continuation = {
        "a_write_allowed": bool(switch_boundary.get("a_write_allowed")) if isinstance(switch_boundary, dict) else False,
        "allowed_a_operations": list(switch_boundary.get("allowed_a_operations") or []) if isinstance(switch_boundary, dict) else [],
        "default_route": switch_boundary.get("default_route") if isinstance(switch_boundary, dict) else None,
        "policy_revision": pol_doc.get("policy_revision") if isinstance(pol_doc, dict) else None,
        "bounded_continuation_only": not allowed,
    }

    invariants = {
        **_owner.STATIC_INVARIANTS,
        "default_b_enabled": default_b_enabled,
        "scope_leases_acquired": scope_leases_acquired,
    }

    story_5_10_handoff = {
        "story_5_10_recommended_status": "ready_for_governed_revocation_review" if allowed else "blocked",
        "next_governance_entrypoint": (
            "b-route-a-revocation"
            if allowed
            else (
                unmet_conditions[0]["next_governance_entrypoint"]
                if unmet_conditions
                else "b-route-sources"
            )
        ),
        "remaining_active_a_task_ids": [r["task_id"] for r in active_a_blocking_exit],
        "remaining_unknown_or_unproven_task_ids": [r["task_id"] for r in unknown_or_unproven],
        "unresolved_pending_operation_ids": [op["operation_id"] for op in active_pending_ops],
        "unresolved_legacy_journal_ids": unresolved_legacy_journal_ids,
        "requires_live_recheck_at_apply_boundary": True,
        "fixture_result_is_not_live_repo_retirement": True,
        "epic_5_completion_requires_story_5_10": True,
    }
    return bounded_live_a_continuation, invariants, story_5_10_handoff


def _render_exit_eligibility_report(
    _owner, diagnostics, master_by_id, pending_state_unknown, active_pending_ops,
    unresolved_legacy_journals, expected_legacy_ids, b_origin_tasks, governed_migrated_to_b,
    completed_with_proven_exit_closure, active_a_blocking_exit, unknown_or_unproven, unproven_hist_ids,
    default_b_enabled, recovery_check, authority_digest_map, authority_digest, reconsume_state,
    consumer_alignment_summary, active_a_count, unknown_count, migrated_count, closure_count,
    pending_count, unmet_conditions, eligibility_status, allowed, reason_code,
    bounded_live_a_continuation, invariants, scope_leases_acquired, story_5_10_handoff,
):
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": True,
        "eligibility_status": eligibility_status,
        "allowed": allowed,
        "reason_code": reason_code,
        "lock_contended": False,
        "scope_leases_acquired": scope_leases_acquired,
        "authority_digest": authority_digest,
        "authority_digest_map": authority_digest_map,
        "default_b_enabled": default_b_enabled,
        "story_5_10_recommended_status": story_5_10_handoff["story_5_10_recommended_status"],
        "counts": {
            "total_taskmaster_tasks": len(master_by_id),
            "b_origin_task_count": len(b_origin_tasks),
            "total_legacy_a_count": len(governed_migrated_to_b) + len(completed_with_proven_exit_closure) + active_a_count + unknown_count,
            "expected_frozen_a_count": len(expected_legacy_ids),
            "governed_migrated_to_b_count": migrated_count,
            "completed_with_proven_exit_closure_count": closure_count,
            "active_a_count": active_a_count,
            "unknown_count": unknown_count,
            "historical_evidence_not_proven_count": len(unproven_hist_ids),
            "unresolved_pending_count": pending_count,
        },
        "classifications": {
            "b_origin_tasks": b_origin_tasks,
            "governed_migrated_to_b": governed_migrated_to_b,
            "completed_with_proven_exit_closure": completed_with_proven_exit_closure,
            "active_a_blocking_exit": active_a_blocking_exit,
            "unknown_or_unproven": unknown_or_unproven,
        },
        "pending_operations": {
            "active_b_route_operations": active_pending_ops,
            "unresolved_legacy_journals": unresolved_legacy_journals,
            "pending_state_unknown": pending_state_unknown,
        },
        "bounded_live_a_continuation": bounded_live_a_continuation,
        "recovery_and_migration_proofs": recovery_check,
        "consumer_alignment": consumer_alignment_summary,
        "reconsume": reconsume_state,
        "unmet_conditions": unmet_conditions,
        "story_5_10_handoff": story_5_10_handoff,
        "diagnostics": diagnostics,
        **_owner.STATIC_INVARIANTS,
        "invariants": invariants,
    }
