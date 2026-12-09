"""Completion verdict verdict task flow dispatch."""

from __future__ import annotations


def _evaluate_task_flow_request(
    _owner, lvl, root_path, payload, task_id, flow_id, master_tasks, task_test_refs, plans,
    bindings, manifest_doc, manifest_tests, scope_doc, loaded_receipts, passed_tests,
    failed_tests, skipped_tests, not_run_blocking, any_protocol_fixture,
    all_receipts_runtime_verified, manual_verified_map, norm_ch7_arg, handoff_doc,
):
    if lvl == "task":
        _owner._eval_task_level(
            root_path,
            payload,
            task_id=task_id,
            master_tasks=master_tasks,
            task_test_refs=task_test_refs,
            plans=plans,
            bindings=bindings,
            manifest_doc=manifest_doc,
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
    elif lvl == "flow":
        _owner._eval_flow_level(
            root_path,
            payload,
            flow_id=flow_id,
            master_tasks=master_tasks,
            plans=plans,
            bindings=bindings,
            manifest_doc=manifest_doc,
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
        )
