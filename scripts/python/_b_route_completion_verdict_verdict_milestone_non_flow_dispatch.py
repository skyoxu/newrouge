"""Completion verdict verdict milestone non flow dispatch."""

from __future__ import annotations


def _evaluate_aggregate_request(
    _owner, lvl, root_path, payload, master_tasks, plans, bindings, manifest_doc, manifest_rel,
    manifest_sha, manifest_tests, scope_doc, loaded_receipts, passed_tests, failed_tests,
    skipped_tests, not_run_blocking, any_protocol_fixture, all_receipts_automated_scope_passed,
    all_receipts_runtime_verified, manual_verified_map, norm_ch7_arg, handoff_doc,
):
    if lvl == "milestone":
        _owner._eval_milestone_level(
            root_path,
            payload,
            master_tasks=master_tasks,
            plans=plans,
            bindings=bindings,
            manifest_doc=manifest_doc,
            manifest_rel=manifest_rel,
            manifest_sha=manifest_sha,
            manifest_tests=manifest_tests,
            scope_doc=scope_doc,
            loaded_receipts=loaded_receipts,
            passed_tests=passed_tests,
            failed_tests=failed_tests,
            skipped_tests=skipped_tests,
            not_run_blocking=not_run_blocking,
            any_protocol_fixture=any_protocol_fixture,
            all_receipts_runtime_verified=all_receipts_runtime_verified,
            manual_verified_map=manual_verified_map,
            chapter7_slice_report=norm_ch7_arg,
            handoff_doc=handoff_doc,
        )
    else:
        _owner._eval_non_flow_level(
            root_path,
            payload,
            plans=plans,
            manifest_tests=manifest_tests,
            scope_doc=scope_doc,
            loaded_receipts=loaded_receipts,
            passed_tests=passed_tests,
            failed_tests=failed_tests,
            skipped_tests=skipped_tests,
            not_run_blocking=not_run_blocking,
            any_protocol_fixture=any_protocol_fixture,
            all_receipts_automated_scope_passed=all_receipts_automated_scope_passed,
            all_receipts_runtime_verified=all_receipts_runtime_verified,
            manual_verified_map=manual_verified_map,
        )
