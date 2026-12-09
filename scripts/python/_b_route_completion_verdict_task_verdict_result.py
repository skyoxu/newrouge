"""Completion verdict task verdict result."""

from __future__ import annotations


def _record_parent_flow_verdicts(
    _owner, payload, missing_tasks, missing_tests, missing_impls, missing_ch7, pending_manual,
    flow_verdicts, mapped_flows,
):
    payload["blocking_participant_task_ids"] = sorted(missing_tasks)
    payload["missing_flow_obligations"] = {
        "missing_tasks": sorted(missing_tasks),
        "missing_tests": sorted(missing_tests),
        "missing_implementations": sorted(missing_impls),
        "missing_chapter7_slices": sorted(missing_ch7),
        "pending_manual_obligations": sorted(set(pending_manual)),
    }
    payload["flow_verdicts"] = flow_verdicts
    payload["flow_completed"] = False
    payload["cumulative_full_mvg_completed"] = False
    payload["milestone_completed"] = False

    if mapped_flows:
        any_missing_impl = bool(missing_tasks or missing_impls or missing_ch7 or pending_manual)
        payload["flow_status"] = "pending" if any_missing_impl else "blocked"
    else:
        payload["flow_status"] = "not_applicable"


def _finish_task_local_verdict(
    _owner, any_protocol_fixture, task_requires_runtime, all_receipts_runtime_verified, payload,
    tid, loaded_receipts, task_local_ok, local_automated_ok, local_pending_manual,
    local_tier_violations, local_missing,
):
    if any_protocol_fixture or (task_requires_runtime and not all_receipts_runtime_verified):
        payload["ok"] = False
        payload["runtime_verified"] = False
        payload["verdict_status"] = "blocked"
        payload["reason_code"] = _owner.codec.ReasonCode.CONFLICT.value
        payload["reason"] = "protocol_fixture_cannot_satisfy_task_local_completion"
        payload["diagnostics"] = [
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"task:{tid}",
                "real_runtime verified receipt (protocol_fixture_only=false)",
                {"protocol_fixture_only": any_protocol_fixture, "receipts_runtime_verified": all_receipts_runtime_verified},
                loaded_receipts[0]["path"],
            )
        ]
        return

    if task_local_ok:
        payload["ok"] = True
        payload["runtime_verified"] = bool(task_requires_runtime and all_receipts_runtime_verified)
        payload["verdict_status"] = "task_local_passed"
        payload["reason_code"] = _owner.codec.ReasonCode.OK.value
        payload["reason"] = "task_local_obligations_satisfied_flow_remains_unclaimed"
    else:
        payload["ok"] = False
        payload["runtime_verified"] = False
        payload["verdict_status"] = "manual_pending" if (local_automated_ok and local_pending_manual) else "blocked"
        rc = _owner.codec.ReasonCode.CONFLICT if local_tier_violations else _owner.codec.ReasonCode.PENDING
        payload["reason_code"] = rc.value
        payload["reason"] = (
            "task_local_manual_obligations_pending"
            if (local_automated_ok and local_pending_manual)
            else "task_local_obligations_unsatisfied"
        )
        payload["diagnostics"] = [
            _owner._diag(
                rc,
                _owner.codec.Stage.CONTENT,
                f"task:{tid}",
                "all task-local current_new, existing_required, and task-bound manual obligations verified",
                {"missing": local_missing, "tier_violations": local_tier_violations, "pending_manual": local_pending_manual},
                payload.get("verification_scope_path"),
            )
        ]
