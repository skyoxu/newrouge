"""Exit evaluation."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_consumer_alignment_state import _may_probe_exit_live_consumer_contracts
from _b_route_a_exit_gate_exit_consumer_alignment_state import _read_exit_consumer_alignment
from _b_route_a_exit_gate_exit_eligibility_verdict import _resolve_exit_eligibility_conditions
from _b_route_a_exit_gate_exit_evaluation_authorities import _observe_exit_eligibility_governance
from _b_route_a_exit_gate_exit_evaluation_classification import _classify_exit_task_inventory
from _b_route_a_exit_gate_exit_live_authority_digest import _seal_and_reconsume_exit_authority
from _b_route_a_exit_gate_exit_live_recovery_diagnostics import _diagnose_exit_blockers_and_recovery
from _b_route_a_exit_gate_exit_report_handoff import _build_exit_eligibility_handoff
from _b_route_a_exit_gate_exit_report_handoff import _render_exit_eligibility_report
from pathlib import Path
from typing import Any


def _evaluate_unlocked_inner(_owner, root_path: Path, *, prior_doc: dict[str, Any] | None, prior_ref: str | None, prior_err: dict[str, Any] | None, scope_leases_acquired: bool, inflight_before_candidates: dict[str, bytes] | None) -> dict[str, Any]:
    diagnostics: list[dict[str, _owner.Any]] = []
    if prior_err is not None:
        diagnostics.append(prior_err)

    authority_missing_or_corrupt, pol_doc, pol_dg, cat_dg, orig_dg, triplet_raw_digests, master_by_id, back_by_id, gameplay_by_id, triplet_projection_digest, task_projections, pub_plans, pub_bindings, committed_pub_digests, closure_proofs, closure_proof_digests, pending_state_unknown, active_pending_ops, unresolved_legacy_journals, active_op_state_digest, frozen_inv, expected_legacy_tasks, expected_legacy_cands, expected_legacy_ids, origins_by_id, catalog_task_index_by_id, expected_from_bindings, three_way_mismatch_reasons = _observe_exit_eligibility_governance(
        _owner, diagnostics, inflight_before_candidates, root_path,
    )

    source_ref_digests, b_origin_tasks, governed_migrated_to_b, completed_with_proven_exit_closure, active_a_blocking_exit, unknown_or_unproven = _classify_exit_task_inventory(
        _owner, diagnostics, root_path, master_by_id, back_by_id, gameplay_by_id, task_projections,
        pub_plans, pub_bindings, closure_proofs, frozen_inv, expected_legacy_tasks,
        expected_legacy_cands, expected_legacy_ids, origins_by_id, catalog_task_index_by_id,
        expected_from_bindings, three_way_mismatch_reasons,
    )

    # Add concise summary diagnostics for active-A and historical_evidence_not_proven sets.
    unproven_hist_ids, switch_boundary, default_b_enabled, recovery_check, recovery_digests = _diagnose_exit_blockers_and_recovery(
        _owner, diagnostics, authority_missing_or_corrupt, pol_doc, root_path, active_a_blocking_exit,
        unknown_or_unproven,
    )

    # 8. Assemble exact authority_digest_map and authority_digest BEFORE any reconsume check.
    authority_digest_map, authority_digest, reconsume_state, reconsume_stale = _seal_and_reconsume_exit_authority(
        _owner, diagnostics, prior_err, pol_dg, cat_dg, orig_dg, triplet_raw_digests,
        triplet_projection_digest, committed_pub_digests, closure_proof_digests, active_op_state_digest,
        frozen_inv, source_ref_digests, recovery_digests, prior_doc, prior_ref,
    )

    # 10. Consumer alignment check via _b_route_consumer_alignment (full live probes on candidate_allow=True).
    candidate_allow = _may_probe_exit_live_consumer_contracts(
        _owner, authority_missing_or_corrupt, inflight_before_candidates, pending_state_unknown,
        active_pending_ops, unresolved_legacy_journals, frozen_inv, active_a_blocking_exit,
        unknown_or_unproven, default_b_enabled, recovery_check, reconsume_stale,
    )
    consumer_alignment_summary: dict[str, _owner.Any]
    consumer_alignment_summary, consumer_alignment_ok = _read_exit_consumer_alignment(
        _owner, diagnostics, authority_missing_or_corrupt, pol_dg, cat_dg, orig_dg,
        inflight_before_candidates, root_path, default_b_enabled, reconsume_stale, candidate_allow,
    )

    # 11. Determine final eligibility_status: "allowed" | "blocked" | "unknown" | "stale".
    active_a_count, unknown_count, migrated_count, closure_count, pending_count, unmet_conditions, unresolved_legacy_journal_ids, eligibility_status, allowed, reason_code = _resolve_exit_eligibility_conditions(
        _owner, diagnostics, prior_err, authority_missing_or_corrupt, pending_state_unknown,
        active_pending_ops, unresolved_legacy_journals, frozen_inv, governed_migrated_to_b,
        completed_with_proven_exit_closure, active_a_blocking_exit, unknown_or_unproven,
        default_b_enabled, recovery_check, reconsume_state, reconsume_stale, prior_doc, prior_ref,
        consumer_alignment_summary, consumer_alignment_ok,
    )

    bounded_live_a_continuation, invariants, story_5_10_handoff = _build_exit_eligibility_handoff(
        _owner, pol_doc, active_pending_ops, active_a_blocking_exit, unknown_or_unproven,
        switch_boundary, default_b_enabled, unmet_conditions, unresolved_legacy_journal_ids, allowed,
        scope_leases_acquired,
    )

    return _render_exit_eligibility_report(
        _owner, diagnostics, master_by_id, pending_state_unknown, active_pending_ops,
        unresolved_legacy_journals, expected_legacy_ids, b_origin_tasks, governed_migrated_to_b,
        completed_with_proven_exit_closure, active_a_blocking_exit, unknown_or_unproven,
        unproven_hist_ids, default_b_enabled, recovery_check, authority_digest_map, authority_digest,
        reconsume_state, consumer_alignment_summary, active_a_count, unknown_count, migrated_count,
        closure_count, pending_count, unmet_conditions, eligibility_status, allowed, reason_code,
        bounded_live_a_continuation, invariants, scope_leases_acquired, story_5_10_handoff,
    )
