"""Completion verdict flow verdict entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_completion_verdict_flow_admission as _flow_admission
import _b_route_completion_verdict_flow_automation as _flow_automation
import _b_route_completion_verdict_flow_result as _flow_result


def _eval_flow_level(
    _owner, root: Path, payload: dict[str, Any], *, flow_id: str | None,
    master_tasks: dict[int, dict[str, Any]], plans: dict[str, dict[str, Any]],
    bindings: dict[str, dict[str, Any]], manifest_doc: dict[str, Any] | None,
    manifest_tests: dict[str, dict[str, Any]], scope_doc: dict[str, Any] | None,
    loaded_receipts: list[dict[str, Any]], passed_tests: dict[str, dict[str, Any]],
    failed_tests: list[dict[str, Any]], skipped_tests: list[dict[str, Any]],
    not_run_blocking: list[dict[str, Any]], any_protocol_fixture: bool,
    all_receipts_runtime_verified: bool, manual_verified_map: dict[str, dict[str, Any]],
    chapter7_slice_report: str | None,
) -> None:
    fid = _flow_admission._validate_completion_flow_request(_owner, flow_id, payload, scope_doc, loaded_receipts)
    manifest_flow, should_evaluate = _flow_admission._resolve_completion_flow_target(_owner, scope_doc, fid, manifest_doc, payload)
    if not should_evaluate:
        return
    dedicated_owners, blocking_participants = _flow_admission._identify_flow_blocking_participants(_owner,
        manifest_doc, bindings, fid, payload, manifest_flow, scope_doc, master_tasks,
    )

    # Evaluate all current-tier obligations for this Flow
    missing_tests, missing_impls, tier_violations, flow_obligations = _flow_automation._check_flow_automated_obligations(_owner,
        scope_doc, fid, passed_tests, failed_tests, manifest_tests, manifest_flow,
    )
    missing_ch7, pending_manual_ids = _flow_automation._combine_flow_slice_and_manual_evidence(_owner,
        root, fid, scope_doc, chapter7_slice_report, plans, bindings, manifest_doc, passed_tests,
        payload, loaded_receipts, manual_verified_map,
    )
    automated_checks_ok = _flow_result._record_flow_prerequisites(_owner,
        manifest_flow, flow_obligations, not_run_blocking, missing_tests, tier_violations, payload, blocking_participants,
        missing_impls, missing_ch7, pending_manual_ids, skipped_tests, failed_tests,
    )
    if _flow_result._record_nonruntime_flow_verdict(_owner,
        any_protocol_fixture, all_receipts_runtime_verified, payload, automated_checks_ok, fid, loaded_receipts,
    ):
        return
    _flow_result._finish_target_flow_verdict(_owner,
        automated_checks_ok, payload, tier_violations, failed_tests, skipped_tests, fid, pending_manual_ids, dedicated_owners,
    )
