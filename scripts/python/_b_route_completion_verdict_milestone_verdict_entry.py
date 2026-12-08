"""Completion verdict milestone verdict entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_completion_verdict_milestone_admission as _milestone_admission
import _b_route_completion_verdict_milestone_ch7 as _milestone_ch7
import _b_route_completion_verdict_milestone_flow_evidence as _milestone_flow_evidence
import _b_route_completion_verdict_milestone_obligations as _milestone_obligations
import _b_route_completion_verdict_milestone_result as _milestone_result


def _eval_milestone_level(
    _owner, root: Path, payload: dict[str, Any], *, master_tasks: dict[int, dict[str, Any]],
    plans: dict[str, dict[str, Any]], bindings: dict[str, dict[str, Any]],
    manifest_doc: dict[str, Any] | None, manifest_rel: str | None, manifest_sha: str | None,
    manifest_tests: dict[str, dict[str, Any]], scope_doc: dict[str, Any] | None,
    loaded_receipts: list[dict[str, Any]], passed_tests: dict[str, dict[str, Any]],
    failed_tests: list[dict[str, Any]], skipped_tests: list[dict[str, Any]],
    not_run_blocking: list[dict[str, Any]], any_protocol_fixture: bool,
    all_receipts_runtime_verified: bool, manual_verified_map: dict[str, dict[str, Any]],
    chapter7_slice_report: str | None, handoff_doc: dict[str, Any] | None,
) -> None:
    (coverage, cov_mode, dedicated_owners, out_of_scope_flow_ids, in_scope_flow_ids,
     existing_required_flow_ids, current_new_flow_ids) = _milestone_admission._load_milestone_flow_classifications(_owner,
        manifest_doc, manifest_rel, manifest_sha, payload, bindings, scope_doc, loaded_receipts,
    )
    if not _milestone_admission._record_partial_manifest_verdict(_owner, cov_mode, manifest_rel, payload):
        return
    if not _milestone_admission._validate_full_milestone_snapshot(_owner, scope_doc, manifest_rel, manifest_sha, payload, root, loaded_receipts):
        return
    # Check blocking participant tasks in cumulative manifest + coverage.blocking_task_ids (modulo dedicated_owners)
    blocking_participants = _milestone_obligations._identify_milestone_blocking_participants(_owner,
        manifest_doc, coverage, dedicated_owners, master_tasks, payload,
    )
    # Check every current_tier obligation in VerificationScope AND every flow/test/handoff in cumulative manifest
    missing_tests, missing_impls, tier_violations, failed_existing_flows, failed_current_flows = _milestone_obligations._observe_milestone_automated_checks(_owner,
        manifest_doc, scope_doc, passed_tests, failed_tests, manifest_tests,
    )
    # Verify committed in-scope Flows are NOT omitted from cumulative manifest
    manifest_flow_ids = _milestone_obligations._track_omitted_milestone_flows(_owner,
        manifest_doc, plans, in_scope_flow_ids, out_of_scope_flow_ids, missing_impls,
        existing_required_flow_ids, failed_existing_flows, failed_current_flows,
    )
    # Enforce Chapter 7 UI closure for ALL in-scope UI-applicable Flows EVEN WHEN --chapter7-slice-report is omitted!
    missing_ch7, ch7_manual_by_flow, ch7_failed_flows = _milestone_ch7._observe_cumulative_chapter7_evidence(_owner,
        manifest_flow_ids, in_scope_flow_ids, out_of_scope_flow_ids, root, scope_doc,
        chapter7_slice_report, plans, bindings, manifest_doc, passed_tests, payload,
    )
    pending_manual_ids = _milestone_ch7._merge_milestone_manual_acceptance(_owner,
        scope_doc, loaded_receipts, ch7_manual_by_flow, handoff_doc, passed_tests, missing_tests,
        manifest_doc, failed_current_flows, failed_existing_flows, manual_verified_map,
    )
    _milestone_flow_evidence._record_manifest_flow_subverdicts(_owner,
        manifest_doc, manifest_tests, passed_tests, missing_tests, tier_violations, blocking_participants,
        ch7_failed_flows, scope_doc, loaded_receipts, ch7_manual_by_flow, manual_verified_map,
        existing_required_flow_ids, failed_existing_flows, current_new_flow_ids, failed_current_flows,
        any_protocol_fixture, all_receipts_runtime_verified, payload,
    )
    automated_ok = _milestone_result._summarize_milestone_evidence(_owner,
        failed_current_flows, failed_existing_flows, not_run_blocking, missing_tests, payload, tier_violations,
        blocking_participants, missing_impls, missing_ch7, pending_manual_ids, failed_tests, skipped_tests,
    )
    if not _milestone_result._check_milestone_runtime_authenticity(_owner,
        any_protocol_fixture, all_receipts_runtime_verified, automated_ok, payload, manifest_rel, loaded_receipts,
    ):
        return
    _milestone_result._finish_cumulative_milestone_verdict(_owner,
        automated_ok, payload, tier_violations, failed_tests, skipped_tests, failed_existing_flows,
        failed_current_flows, missing_impls, missing_ch7, manifest_rel, pending_manual_ids,
    )
