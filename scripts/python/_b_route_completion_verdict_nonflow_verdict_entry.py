"""Completion verdict nonflow verdict entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_completion_verdict_nonflow_admission as _nonflow_admission
import _b_route_completion_verdict_nonflow_evidence as _nonflow_evidence
import _b_route_completion_verdict_nonflow_result as _nonflow_result


def _eval_non_flow_level(
    _owner, root: Path, payload: dict[str, Any], *, plans: dict[str, dict[str, Any]],
    manifest_tests: dict[str, dict[str, Any]], scope_doc: dict[str, Any] | None,
    loaded_receipts: list[dict[str, Any]], passed_tests: dict[str, dict[str, Any]],
    failed_tests: list[dict[str, Any]], skipped_tests: list[dict[str, Any]],
    not_run_blocking: list[dict[str, Any]], any_protocol_fixture: bool,
    all_receipts_automated_scope_passed: bool, all_receipts_runtime_verified: bool,
    manual_verified_map: dict[str, dict[str, Any]],
) -> None:
    non_flow_obs = _nonflow_admission._require_adopted_non_flow_obligations(_owner, payload, scope_doc, loaded_receipts)
    missing_rationale, missing_tests, missing_impls, tier_violations = _nonflow_admission._verify_non_flow_rationale_and_tests(_owner,
        plans, non_flow_obs, passed_tests, failed_tests, manifest_tests,
    )
    impacted_flow_obs, failed_impacted_flows, pending_manual_ids = _nonflow_evidence._observe_non_flow_regression_obligations(_owner,
        scope_doc, passed_tests, failed_tests, manifest_tests, loaded_receipts, manual_verified_map,
        payload, tier_violations, missing_tests, missing_impls, missing_rationale,
    )
    if _nonflow_result._reject_failed_non_flow_obligations(_owner,
        missing_rationale, missing_tests, missing_impls, tier_violations, failed_tests,
        skipped_tests, not_run_blocking, failed_impacted_flows, payload,
    ):
        return

    if not impacted_flow_obs:
        return _nonflow_result._finish_pure_non_flow_completion(_owner,
            any_protocol_fixture, all_receipts_automated_scope_passed, payload, loaded_receipts, pending_manual_ids,
        )
    _nonflow_result._finish_non_flow_with_runtime_regressions(_owner,
        any_protocol_fixture, all_receipts_runtime_verified, payload, loaded_receipts, pending_manual_ids,
    )
