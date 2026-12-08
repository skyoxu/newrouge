"""Completion verdict verdict eval inputs."""

from __future__ import annotations

import _b_route_completion_verdict_verdict_milestone_non_flow_dispatch as _verdict_milestone_non_flow_dispatch
import _b_route_completion_verdict_verdict_path_inputs as _verdict_path_inputs
import _b_route_completion_verdict_verdict_receipt_inputs as _verdict_receipt_inputs
import _b_route_completion_verdict_verdict_scope_inputs as _verdict_scope_inputs
import _b_route_completion_verdict_verdict_task_flow_dispatch as _verdict_task_flow_dispatch


def _evaluate_requested_completion_scope(
    _owner, root_path, payload, lvl, task_id, flow_id, receipt_paths, manifest_path,
    verification_scope_path, chapter7_slice_report, manual_signoff_path, milestone_handoff_path,
    inline_handoff,
):
    (norm_receipts, norm_manifest_arg, norm_scope_arg, norm_ch7_arg,
     norm_manual_arg, norm_handoff_arg) = _verdict_path_inputs._normalize_completion_evidence_paths(_owner,
        receipt_paths, manifest_path, verification_scope_path, chapter7_slice_report,
        manual_signoff_path, milestone_handoff_path,
    )
    handoff_doc, norm_scope_arg, norm_manifest_arg = _verdict_path_inputs._observe_optional_completion_handoff(_owner,
        root_path, norm_handoff_arg, norm_scope_arg, norm_manifest_arg, task_id, inline_handoff,
    )
    master_tasks = _owner._load_master_tasks(root_path)
    task_test_refs = _owner._load_task_test_refs(root_path)
    plans, bindings = _owner._load_committed_plans_and_bindings(root_path)
    scope_doc, manifest_doc, manifest_rel, manifest_sha, manifest_tests = _verdict_scope_inputs._observe_completion_scope_manifest(_owner,
        root_path, norm_scope_arg, norm_manifest_arg, handoff_doc, norm_handoff_arg, payload,
    )
    loaded_receipts, snap_digest = _verdict_receipt_inputs._pin_completion_receipts_to_snapshot(_owner,
        root_path, norm_receipts, scope_doc, manifest_tests, manifest_doc, manifest_rel, manifest_sha, payload,
    )
    (passed_tests, failed_tests, skipped_tests, not_run_blocking, any_protocol_fixture,
     all_receipts_automated_scope_passed, all_receipts_runtime_verified, manual_verified_map) = _verdict_receipt_inputs._summarize_completion_runtime_evidence(_owner,
        root_path, loaded_receipts, scope_doc, norm_manual_arg, snap_digest, payload,
    )
    if lvl in ("task", "flow"):
        _verdict_task_flow_dispatch._evaluate_task_flow_request(_owner,
            lvl, root_path, payload, task_id, flow_id, master_tasks, task_test_refs, plans, bindings,
            manifest_doc, manifest_tests, scope_doc, loaded_receipts, passed_tests, failed_tests, skipped_tests,
            not_run_blocking, any_protocol_fixture, all_receipts_runtime_verified, manual_verified_map, norm_ch7_arg, handoff_doc,
        )
    else:
        _verdict_milestone_non_flow_dispatch._evaluate_aggregate_request(_owner,
            lvl, root_path, payload, master_tasks, plans, bindings, manifest_doc, manifest_rel,
            manifest_sha, manifest_tests, scope_doc, loaded_receipts, passed_tests, failed_tests, skipped_tests,
            not_run_blocking, any_protocol_fixture, all_receipts_automated_scope_passed,
            all_receipts_runtime_verified, manual_verified_map, norm_ch7_arg, handoff_doc,
        )
