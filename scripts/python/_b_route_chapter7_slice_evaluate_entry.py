"""Evaluate a selected Chapter 7 slice through the existing evidence gates."""

from __future__ import annotations

import _b_route_chapter7_slice_evaluate_evidence as _slice_evidence
import _b_route_chapter7_slice_evaluate_gaps as _slice_gaps
import _b_route_chapter7_slice_evaluate_inputs as _slice_inputs
import _b_route_chapter7_slice_evaluate_obligations as _slice_obligations
import _b_route_chapter7_slice_evaluate_routes as _slice_routes
import _b_route_chapter7_slice_evaluate_scope as _slice_scope
import _b_route_chapter7_slice_evaluate_summary as _slice_summary


def _evaluate_selected_slice(
    m,
    root_path, selector, profile_path, evidence_dir, ui_evidence, gap_input, operation, delivery_profile,
):
    norm_flow_id, norm_slice, _ = selector
    inputs, error = _slice_inputs._read_slice_inputs(m, root_path, selector, profile_path, gap_input)
    if error is not None:
        return error
    selection = _slice_inputs._discover_slice_targets(m,
        root_path, selector, inputs.b_ctx, inputs.bucket_cfg, inputs.profile_rel_ref,
    )
    raw_evidence, ev_diags = m._collect_ui_evidence_records(
        root_path, target_tids=selection.target_tids, evidence_dir=evidence_dir, ui_evidence_arg=ui_evidence,
    )
    if ev_diags:
        return _slice_inputs._invalid_evidence_input_report(m, root_path, selector, selection, ev_diags)
    tamper = _slice_routes._check_slice_tamper(m, root_path, selector, selection, inputs)
    if norm_flow_id and inputs.is_b_repo and norm_flow_id not in selection.matched_flow_docs:
        return _slice_routes._unknown_target_flow_report(m, root_path, selector, selection, tamper)
    if not inputs.is_b_repo:
        return _slice_routes._legacy_slice_report(m, root_path, selector, selection, inputs.bucket_cfg, inputs.profile_rel_ref, tamper)
    result = _slice_scope._evaluate_slice_task_gates(m, root_path, operation, selection, inputs.b_ctx, tamper)
    semantic = _slice_scope._gather_committed_ui_scope(m, inputs.b_ctx, selection, inputs.bucket_cfg)
    non_ui_report = _slice_scope._verified_non_ui_slice(m, root_path, selector, selection, inputs, semantic, result)
    if non_ui_report is not None:
        return non_ui_report
    _slice_scope._block_unmapped_ui_flow(m, root_path, selector, selection, result)
    declared_ui = _slice_obligations._collect_declared_ui(m, selection, inputs, semantic)
    manifest_docs = _slice_obligations._read_slice_manifests(m, root_path, selection, semantic, result, declared_ui)
    _slice_obligations._check_declared_ui_requirements(m, root_path, selector, selection, inputs, semantic, result, declared_ui)
    runtime = _slice_evidence._reuse_slice_runtime_evidence(m, root_path, selector, selection, result, raw_evidence, delivery_profile)
    wiring_report = _slice_evidence._inspect_slice_wiring(m, root_path, selection, result, semantic)
    _slice_evidence._inspect_bound_slice_tests(m, root_path, selection, result, semantic, runtime, manifest_docs)
    _slice_summary._append_pending_coverage(m, root_path, selector, selection, semantic, result, runtime, wiring_report)
    _slice_summary._append_manual_slice_items(m, root_path, selection, semantic, result, declared_ui)
    manual_regions_preserved = _slice_evidence._verify_final_manual_regions(m, root_path, selection, inputs, result, tamper, wiring_report)
    governed_gap_routing, proposed_governed_deltas = _slice_gaps._route_ui_gap(m, root_path, selector, selection, inputs, semantic, result)
    return _slice_summary._governed_slice_report(m,
        selector, selection, result, runtime, declared_ui, wiring_report, governed_gap_routing,
        proposed_governed_deltas, manual_regions_preserved,
    )
