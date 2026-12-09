"""Completion verdict milestone result."""

from __future__ import annotations


def _summarize_milestone_evidence(
    _owner, failed_current_flows, failed_existing_flows, not_run_blocking, missing_tests, payload,
    tier_violations, blocking_participants, missing_impls, missing_ch7, pending_manual_ids,
    failed_tests, skipped_tests,
):
    for fid in sorted(failed_current_flows | failed_existing_flows):
        if fid in payload["flow_verdicts"]:
            payload["flow_verdicts"][fid]["flow_completed"] = False
            if payload["flow_verdicts"][fid]["flow_status"] == "completed":
                payload["flow_verdicts"][fid]["flow_status"] = "blocked"
        else:
            payload["flow_verdicts"][fid] = {
                "flow_id": fid,
                "flow_completed": False,
                "flow_status": "blocked",
            }

    for nr in not_run_blocking:
        missing_tests.add(str(nr.get("id") or ""))

    payload["failed_existing_flows"] = sorted(failed_existing_flows)
    payload["evidence_tier_violations"] = tier_violations
    payload["missing_flow_obligations"] = {
        "missing_tasks": blocking_participants,
        "missing_tests": sorted(missing_tests),
        "missing_implementations": sorted(missing_impls),
        "missing_chapter7_slices": sorted(set(missing_ch7)),
        "pending_manual_obligations": pending_manual_ids,
    }

    automated_ok = (
        not blocking_participants
        and not missing_tests
        and not missing_impls
        and not missing_ch7
        and not tier_violations
        and not failed_tests
        and not skipped_tests
        and not not_run_blocking
        and not failed_existing_flows
        and not failed_current_flows
    )
    return automated_ok


def _check_milestone_runtime_authenticity(
    _owner, any_protocol_fixture, all_receipts_runtime_verified, automated_ok, payload,
    manifest_rel, loaded_receipts,
):
    if any_protocol_fixture or not all_receipts_runtime_verified:
        payload["protocol_fixture_satisfied_only"] = automated_ok
        payload["automated_milestone_passed"] = False
        payload["cumulative_full_mvg_completed"] = False
        payload["milestone_completed"] = False
        payload["runtime_verified"] = False
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = "protocol_fixture_cannot_satisfy_cumulative_full_mvg"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                manifest_rel,
                "real_runtime verified receipt (runtime_verified=true, protocol_fixture_only=false)",
                {"protocol_fixture_only": any_protocol_fixture, "receipts_runtime_verified": all_receipts_runtime_verified},
                loaded_receipts[0]["path"],
            )
        ]
        return False
    return True


def _finish_cumulative_milestone_verdict(
    _owner, automated_ok, payload, tier_violations, failed_tests, skipped_tests,
    failed_existing_flows, failed_current_flows, missing_impls, missing_ch7, manifest_rel,
    pending_manual_ids,
):
    if not automated_ok:
        payload["automated_milestone_passed"] = False
        payload["cumulative_full_mvg_completed"] = False
        payload["milestone_completed"] = False
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        rc = _owner.codec.ReasonCode.CONFLICT if (failed_existing_flows or tier_violations or failed_tests or skipped_tests) else _owner.codec.ReasonCode.PENDING
        payload["reason_code"] = rc.value
        if failed_existing_flows:
            payload["reason"] = "existing_required_flow_regression_blocks_milestone"
        elif failed_current_flows or missing_impls:
            payload["reason"] = "current_new_in_scope_obligations_incomplete"
        elif missing_ch7:
            payload["reason"] = "cumulative_full_mvg_chapter7_ui_closure_missing"
        elif tier_violations:
            payload["reason"] = "evidence_tier_substitution_forbidden"
        else:
            payload["reason"] = "cumulative_full_mvg_obligations_incomplete"
        payload["diagnostics"] = [
            _owner._diag(
                rc,
                _owner.codec.Stage.CONTENT,
                manifest_rel,
                "all cumulative full-MVG existing_required, current_new, handoff, Chapter 7, and other_verification obligations passed on one snapshot",
                {
                    "failed_existing_flows": sorted(failed_existing_flows),
                    "failed_current_flows": sorted(failed_current_flows),
                    "missing_flow_obligations": payload["missing_flow_obligations"],
                    "evidence_tier_violations": tier_violations,
                },
                manifest_rel,
            )
        ]
        return

    payload["automated_milestone_passed"] = True
    payload["runtime_verified"] = True
    if pending_manual_ids:
        payload["manual_pending"] = True
        payload["cumulative_full_mvg_completed"] = False
        payload["milestone_completed"] = False
        payload["ok"] = False
        payload["verdict_status"] = "manual_pending"
        payload["reason_code"] = _owner.codec.ReasonCode.PENDING.value
        payload["reason"] = "cumulative_full_mvg_manual_obligations_pending"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.PENDING,
                _owner.codec.Stage.CONTENT,
                manifest_rel,
                "manual signoff matching exact scope_id and snapshot_digest",
                {"pending_manual_obligations": pending_manual_ids},
                manifest_rel,
            )
        ]
        return

    payload["manual_pending"] = False
    payload["verified_scope"] = "full"
    payload["cumulative_full_mvg_completed"] = True
    payload["milestone_completed"] = True
    payload["ok"] = True
    payload["verdict_status"] = "cumulative_full_mvg_completed"
    payload["reason_code"] = _owner.codec.ReasonCode.OK.value
    payload["reason"] = "cumulative_full_mvg_verified_on_single_snapshot"
