"""Completion verdict flow result."""

from __future__ import annotations


def _record_flow_prerequisites(
    _owner, manifest_flow, flow_obligations, not_run_blocking, missing_tests, tier_violations,
    payload, blocking_participants, missing_impls, missing_ch7, pending_manual_ids, skipped_tests,
    failed_tests,
):
    flow_test_id_set = set(manifest_flow.get("test_ids") or []) if manifest_flow else set()
    for obl in flow_obligations:
        flow_test_id_set.update(obl.get("test_ids") or [])
    flow_not_run = [nr for nr in not_run_blocking if str(nr.get("id") or "") in flow_test_id_set]
    for nr in flow_not_run:
        missing_tests.add(str(nr.get("id") or ""))

    payload["evidence_tier_violations"] = tier_violations
    payload["missing_flow_obligations"] = {
        "missing_tasks": blocking_participants,
        "missing_tests": sorted(missing_tests),
        "missing_implementations": sorted(missing_impls),
        "missing_chapter7_slices": missing_ch7,
        "pending_manual_obligations": pending_manual_ids,
    }

    automated_checks_ok = (
        not blocking_participants
        and not missing_tests
        and not missing_impls
        and not missing_ch7
        and not tier_violations
        and not skipped_tests
        and not any(f.get("test_id") in flow_test_id_set for f in failed_tests)
    )
    return automated_checks_ok


def _record_nonruntime_flow_verdict(
    _owner, any_protocol_fixture, all_receipts_runtime_verified, payload, automated_checks_ok,
    fid, loaded_receipts,
):
    if any_protocol_fixture or not all_receipts_runtime_verified:
        payload["protocol_fixture_satisfied_only"] = automated_checks_ok
        payload["automated_flow_passed"] = False
        payload["runtime_verified"] = False
        payload["flow_completed"] = False
        payload["flow_status"] = "protocol_fixture_only" if automated_checks_ok else "blocked"
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = "protocol_fixture_cannot_satisfy_real_runtime_flow_completion"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"flow:{fid}",
                "real_runtime verified receipt (protocol_fixture_only=false)",
                {"protocol_fixture_only": any_protocol_fixture, "receipts_runtime_verified": all_receipts_runtime_verified},
                loaded_receipts[0]["path"],
            )
        ]
        return True
    return False


def _finish_target_flow_verdict(
    _owner, automated_checks_ok, payload, tier_violations, failed_tests, skipped_tests, fid,
    pending_manual_ids, dedicated_owners,
):
    if not automated_checks_ok:
        payload["automated_flow_passed"] = False
        payload["flow_completed"] = False
        payload["flow_status"] = "blocked" if (tier_violations or failed_tests or skipped_tests) else "pending"
        payload["ok"] = False
        payload["verdict_status"] = "blocked"
        rc = _owner.codec.ReasonCode.CONFLICT if (tier_violations or failed_tests or skipped_tests) else _owner.codec.ReasonCode.PENDING
        payload["reason_code"] = rc.value
        payload["reason"] = "evidence_tier_substitution_forbidden" if tier_violations else "flow_obligations_incomplete"
        payload["diagnostics"] = [
            _owner._diag(
                rc,
                _owner.codec.Stage.CONTENT,
                f"flow:{fid}",
                "all required flow obligations, participant tasks, Chapter 7 slice, and exact evidence tiers satisfied",
                {
                    "missing_flow_obligations": payload["missing_flow_obligations"],
                    "evidence_tier_violations": tier_violations,
                },
                payload.get("verification_scope_path"),
            )
        ]
        return

    # Automated Flow checks passed with real runtime! Now check manual obligations.
    payload["automated_flow_passed"] = True
    payload["runtime_verified"] = True
    if pending_manual_ids:
        payload["manual_pending"] = True
        payload["flow_completed"] = False
        payload["flow_status"] = "manual_pending"
        payload["ok"] = False
        payload["verdict_status"] = "manual_pending"
        payload["reason_code"] = _owner.codec.ReasonCode.PENDING.value
        payload["reason"] = "manual_obligations_pending_human_signoff"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.PENDING,
                _owner.codec.Stage.CONTENT,
                f"flow:{fid}",
                "signed manual acceptance covering all applicable manual_obligations",
                {"pending_manual_obligations": pending_manual_ids},
                payload.get("verification_scope_path"),
            )
        ]
        return

    payload["manual_pending"] = False
    payload["flow_completed"] = True
    payload["flow_status"] = "completed"
    payload["ok"] = True
    payload["verdict_status"] = "flow_completed"
    payload["reason_code"] = _owner.codec.ReasonCode.OK.value
    payload["reason"] = "target_flow_completed_with_verified_runtime_and_manual_evidence"
    payload["flow_verdicts"][fid] = {
        "flow_id": fid,
        "flow_completed": True,
        "flow_status": "completed",
        "dedicated_integration_owner_task_ids": sorted(dedicated_owners),
    }
