"""Completion verdict task verdict entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_completion_verdict_task_flow_obligations as _task_flow_obligations
import _b_route_completion_verdict_task_local_evidence as _task_local_evidence
import _b_route_completion_verdict_task_verdict_admission as _task_verdict_admission
import _b_route_completion_verdict_task_verdict_result as _task_verdict_result


def _eval_task_level(
    _owner, root: Path, payload: dict[str, Any], *, task_id: int | str | None,
    master_tasks: dict[int, dict[str, Any]], task_test_refs: dict[int, set[str]],
    plans: dict[str, dict[str, Any]], bindings: dict[str, dict[str, Any]],
    manifest_doc: dict[str, Any] | None, manifest_tests: dict[str, dict[str, Any]],
    scope_doc: dict[str, Any] | None, loaded_receipts: list[dict[str, Any]],
    passed_tests: dict[str, dict[str, Any]], failed_tests: list[dict[str, Any]],
    skipped_tests: list[dict[str, Any]], not_run_blocking: list[dict[str, Any]],
    any_protocol_fixture: bool, all_receipts_runtime_verified: bool,
    manual_verified_map: dict[str, dict[str, Any]], chapter7_slice_report: str | None,
    handoff_doc: dict[str, Any] | None,
) -> None:
    tid = _task_verdict_admission._validate_task_completion_request(_owner, task_id, payload, master_tasks, scope_doc, loaded_receipts)
    mapped_flows, dedicated_owners = _task_verdict_admission._get_task_associated_flows(_owner,
        bindings, tid, manifest_doc, scope_doc, payload,
    )
    test_ref_owners, tid_test_ref_ids, tid_handoff_test_ids, tid_assigned_oids = _task_verdict_admission._collect_task_evidence_ownership(_owner,
        manifest_tests, task_test_refs, tid, manifest_doc, dedicated_owners, bindings,
    )
    (local_missing, local_tier_violations, local_pending_manual, evaluated_local_count,
     checked_test_ids, task_requires_runtime) = _task_local_evidence._verify_task_local_scope_obligations(_owner,
        scope_doc, tid, tid_assigned_oids, manual_verified_map, test_ref_owners, tid_handoff_test_ids,
        manifest_tests, passed_tests, failed_tests,
    )
    evaluated_local_count, task_requires_runtime = _task_local_evidence._verify_task_direct_runtime_tests(_owner,
        tid, tid_test_ref_ids, tid_handoff_test_ids, checked_test_ids, manifest_tests, passed_tests,
        local_missing, local_tier_violations, evaluated_local_count, task_requires_runtime,
    )
    local_automated_ok, task_local_ok = _task_local_evidence._finish_task_local_evidence(_owner,
        handoff_doc, evaluated_local_count, passed_tests, tid, local_missing, manual_verified_map,
        local_pending_manual, skipped_tests, local_tier_violations, any_protocol_fixture,
        task_requires_runtime, all_receipts_runtime_verified, payload,
    )
    missing_tasks, missing_tests, missing_impls, missing_ch7, pending_manual, flow_verdicts = _task_flow_obligations._summarize_incomplete_parent_flows(_owner,
        mapped_flows, manifest_doc, bindings, master_tasks, scope_doc, manual_verified_map,
        passed_tests, failed_tests, manifest_tests, root, chapter7_slice_report, plans, loaded_receipts,
        local_pending_manual,
    )
    _task_verdict_result._record_parent_flow_verdicts(_owner,
        payload, missing_tasks, missing_tests, missing_impls, missing_ch7, pending_manual, flow_verdicts, mapped_flows,
    )
    _task_verdict_result._finish_task_local_verdict(_owner,
        any_protocol_fixture, task_requires_runtime, all_receipts_runtime_verified, payload, tid, loaded_receipts,
        task_local_ok, local_automated_ok, local_pending_manual, local_tier_violations, local_missing,
    )
