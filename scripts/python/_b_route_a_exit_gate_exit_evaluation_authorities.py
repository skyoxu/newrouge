"""Exit evaluation authorities."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_governance_document_reads import _load_exit_catalog_and_closure_indexes
from _b_route_a_exit_gate_exit_governance_document_reads import _read_exit_governance_documents
from _b_route_a_exit_gate_exit_governance_document_reads import _verify_exit_catalog_head_refs
from _b_route_a_exit_gate_exit_pending_operation_state import _inspect_exit_pending_index
from _b_route_a_exit_gate_exit_pending_operation_state import _inspect_legacy_journals_and_digest
from _b_route_a_exit_gate_exit_task_origin_inventory import _index_exit_catalog_tasks_and_bindings
from _b_route_a_exit_gate_exit_task_origin_inventory import _index_exit_frozen_tasks_and_origins
from _b_route_a_exit_gate_exit_task_origin_reconciliation import _reconcile_exit_origin_authorities
from _b_route_a_exit_gate_exit_task_triplet import _build_exit_task_join
from _b_route_a_exit_gate_exit_task_triplet import _project_exit_task_definitions
from _b_route_a_exit_gate_exit_task_triplet import _read_exit_task_triplet


def _observe_exit_eligibility_governance(_owner, diagnostics, inflight_before_candidates, root_path):
    authority_missing_or_corrupt, pol_doc, cat_raw, cat_doc, orig_doc, pol_dg, cat_dg, orig_dg = _read_exit_governance_documents(
        _owner, diagnostics, inflight_before_candidates, root_path,
    )

    authority_missing_or_corrupt = _verify_exit_catalog_head_refs(
        _owner, diagnostics, authority_missing_or_corrupt, cat_doc, pol_dg, orig_dg,
    )

    # 2. Load Taskmaster triplet (.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json).
    authority_missing_or_corrupt, triplet_raw_digests, master_by_id, back_by_id, gameplay_by_id, m_raw, m_doc, m_err, view_docs, view_raws = _read_exit_task_triplet(
        _owner, diagnostics, authority_missing_or_corrupt, root_path,
    )

    authority_missing_or_corrupt = _build_exit_task_join(
        _owner, diagnostics, authority_missing_or_corrupt, inflight_before_candidates, pol_doc, root_path,
        cat_raw, cat_doc, orig_doc, m_raw, m_doc, m_err, view_docs, view_raws,
    )

    # Compute exact definition projection digests & live statuses for every master task.
    authority_missing_or_corrupt, triplet_projection_digest, task_projections = _project_exit_task_definitions(
        _owner, diagnostics, authority_missing_or_corrupt, triplet_raw_digests, master_by_id, back_by_id,
        gameplay_by_id,
    )

    # 3. Verify catalog publications & optional governed exit-closure proofs.
    authority_missing_or_corrupt, pub_plans, pub_bindings, committed_pub_digests, closure_proofs, closure_proof_digests = _load_exit_catalog_and_closure_indexes(
        _owner, diagnostics, authority_missing_or_corrupt, pol_doc, root_path, cat_doc, pol_dg,
    )

    # 4. Inspect active pending operations & unresolved legacy journals.
    pending_state_unknown, active_pending_ops, unresolved_legacy_journals, pending_index_raw = _inspect_exit_pending_index(
        _owner, diagnostics, root_path,
    )

    pending_state_unknown, active_op_state_digest = _inspect_legacy_journals_and_digest(
        _owner, diagnostics, root_path, pending_state_unknown, active_pending_ops,
        unresolved_legacy_journals, pending_index_raw,
    )

    # 5. Load & validate policy.frozen_a_refs snapshot(s).
    (authority_missing_or_corrupt, frozen_inv, expected_legacy_tasks, expected_legacy_cands, expected_legacy_ids, origins_by_id, duplicate_origin_ids) = _index_exit_frozen_tasks_and_origins(
        _owner, diagnostics, authority_missing_or_corrupt, pol_doc, root_path, orig_doc,
    )

    authority_missing_or_corrupt, catalog_task_index_by_id, duplicate_catalog_task_ids, expected_from_bindings = _index_exit_catalog_tasks_and_bindings(
        _owner, diagnostics, authority_missing_or_corrupt, cat_doc, pub_bindings,
    )

    (authority_missing_or_corrupt, three_way_mismatch_reasons) = _reconcile_exit_origin_authorities(
        _owner, diagnostics, authority_missing_or_corrupt, cat_doc, orig_doc, back_by_id, gameplay_by_id,
        origins_by_id, duplicate_origin_ids, catalog_task_index_by_id, duplicate_catalog_task_ids,
        expected_from_bindings,
    )
    return authority_missing_or_corrupt, pol_doc, pol_dg, cat_dg, orig_dg, triplet_raw_digests, master_by_id, back_by_id, gameplay_by_id, triplet_projection_digest, task_projections, pub_plans, pub_bindings, committed_pub_digests, closure_proofs, closure_proof_digests, pending_state_unknown, active_pending_ops, unresolved_legacy_journals, active_op_state_digest, frozen_inv, expected_legacy_tasks, expected_legacy_cands, expected_legacy_ids, origins_by_id, catalog_task_index_by_id, expected_from_bindings, three_way_mismatch_reasons
