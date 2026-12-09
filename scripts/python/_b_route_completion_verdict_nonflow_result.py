"""Completion verdict nonflow result."""

from __future__ import annotations


def _reject_failed_non_flow_obligations(
    _owner, missing_rationale, missing_tests, missing_impls, tier_violations, failed_tests,
    skipped_tests, not_run_blocking, failed_impacted_flows, payload,
):
    if missing_rationale or missing_tests or missing_impls or tier_violations or failed_tests or skipped_tests or not_run_blocking or failed_impacted_flows:
        payload["non_flow_completed"] = False
        payload["runtime_verified"] = False
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = (
            "non_flow_missing_adopted_exemption_rationale" if missing_rationale else
            "non_flow_impacted_mvg_regressions_failed" if failed_impacted_flows else
            "non_flow_other_verification_unsatisfied"
        )
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                payload.get("verification_scope_path"),
                "adopted non-Flow rationale in applicability+requirement_verification + passing other_verification evidence + any impacted MVG regressions",
                {
                    "missing_rationale": sorted(set(missing_rationale)),
                    "failed_impacted_flows": sorted(failed_impacted_flows),
                    "missing_flow_obligations": payload["missing_flow_obligations"],
                },
                payload.get("verification_scope_path"),
            )
        ]
        return True
    return False


def _finish_pure_non_flow_completion(
    _owner, any_protocol_fixture, all_receipts_automated_scope_passed, payload, loaded_receipts,
    pending_manual_ids,
):
    if any_protocol_fixture or not all_receipts_automated_scope_passed:
        payload["protocol_fixture_satisfied_only"] = bool(any_protocol_fixture)
        payload["non_flow_completed"] = False
        payload["runtime_verified"] = False
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = "protocol_fixture_or_incomplete_receipt_cannot_satisfy_non_flow_completion"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                loaded_receipts[0]["path"],
                "non-fixture receipt with automated_scope_passed=true for pure non-Flow other_verification",
                {
                    "protocol_fixture_only": any_protocol_fixture,
                    "automated_scope_passed": all_receipts_automated_scope_passed,
                },
                loaded_receipts[0]["path"],
            )
        ]
        return
    if pending_manual_ids:
        payload["manual_pending"] = True
        payload["non_flow_completed"] = False
        payload["runtime_verified"] = False
        payload["ok"] = False
        payload["verdict_status"] = "manual_pending"
        payload["reason_code"] = _owner.codec.ReasonCode.PENDING.value
        payload["reason"] = "non_flow_manual_obligations_pending"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.PENDING,
                _owner.codec.Stage.CONTENT,
                payload.get("verification_scope_path"),
                "manual signoff covering applicable non-Flow manual obligations",
                {"pending_manual_obligations": pending_manual_ids},
                payload.get("verification_scope_path"),
            )
        ]
        return
    payload["manual_pending"] = False
    payload["non_flow_completed"] = True
    payload["runtime_verified"] = False
    payload["flow_completed"] = False
    payload["cumulative_full_mvg_completed"] = False
    payload["milestone_completed"] = False
    payload["ok"] = True
    payload["verdict_status"] = "non_flow_completed"
    payload["reason_code"] = _owner.codec.ReasonCode.OK.value
    payload["reason"] = "legal_non_flow_other_verification_completed"
    return


def _finish_non_flow_with_runtime_regressions(
    _owner, any_protocol_fixture, all_receipts_runtime_verified, payload, loaded_receipts,
    pending_manual_ids,
):
    if any_protocol_fixture or not all_receipts_runtime_verified:
        payload["protocol_fixture_satisfied_only"] = True
        payload["non_flow_completed"] = False
        payload["runtime_verified"] = False
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = "flow_impacting_non_flow_requires_real_runtime_verified_receipt"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                loaded_receipts[0]["path"],
                "real_runtime verified receipt (runtime_verified=true, protocol_fixture_only=false) for impacted MVG flows",
                {
                    "protocol_fixture_only": any_protocol_fixture,
                    "receipts_runtime_verified": all_receipts_runtime_verified,
                },
                loaded_receipts[0]["path"],
            )
        ]
        return

    if pending_manual_ids:
        payload["manual_pending"] = True
        payload["non_flow_completed"] = False
        payload["runtime_verified"] = True
        payload["ok"] = False
        payload["verdict_status"] = "manual_pending"
        payload["reason_code"] = _owner.codec.ReasonCode.PENDING.value
        payload["reason"] = "non_flow_manual_obligations_pending"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.PENDING,
                _owner.codec.Stage.CONTENT,
                payload.get("verification_scope_path"),
                "manual signoff covering applicable manual obligations",
                {"pending_manual_obligations": pending_manual_ids},
                payload.get("verification_scope_path"),
            )
        ]
        return

    payload["manual_pending"] = False
    payload["non_flow_completed"] = True
    payload["runtime_verified"] = True
    payload["flow_completed"] = False
    payload["cumulative_full_mvg_completed"] = False
    payload["milestone_completed"] = False
    payload["ok"] = True
    payload["verdict_status"] = "non_flow_completed"
    payload["reason_code"] = _owner.codec.ReasonCode.OK.value
    payload["reason"] = "legal_non_flow_and_impacted_mvg_completed"
