"""Exit closure proof validation."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_closure_item_evidence import _verify_exit_closure_evidence
from _b_route_a_exit_gate_exit_closure_item_receipt import _read_exit_closure_receipt
from _b_route_a_exit_gate_exit_closure_item_receipt import _validate_exit_closure_receipt


def _index_exit_closure_items(
    _owner, proofs_by_task, proof_digests, any_corrupt, diagnostics, fpath, live_dg, root, closures,
    catalog_receipts_by_op, policy_live_digest,
):
    for item in closures:
        section_continues, any_corrupt, tid, op_id, ev_refs, receipt_doc, seals_policy, receipt_entry = _read_exit_closure_receipt(
            _owner, any_corrupt, diagnostics, fpath, item, catalog_receipts_by_op,
            policy_live_digest,
        )
        if section_continues:
            continue
        section_continues, any_corrupt = _validate_exit_closure_receipt(
            _owner, any_corrupt, diagnostics, fpath, live_dg, item, tid, op_id, ev_refs,
            receipt_entry, receipt_doc, seals_policy,
        )
        if section_continues:
            continue
        section_continues, any_corrupt = _verify_exit_closure_evidence(
            _owner, proofs_by_task, proof_digests, any_corrupt, diagnostics, fpath, root,
            live_dg, item, tid, ev_refs,
        )
        if section_continues:
            continue
    return any_corrupt
