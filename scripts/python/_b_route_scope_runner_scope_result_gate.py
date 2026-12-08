"""Scope runner scope result gate."""

from __future__ import annotations


def _scope_receipt_can_pass(_owner, state) -> bool:
    executed_by_id = {item["id"]: item for item in state.receipt["executed_tests"]}
    blocking_not_run = [item for item in state.receipt["not_run"] if item.get("blocking_current_delivery")]
    failed_exec = [item for item in state.receipt["executed_tests"] if item.get("status") != "passed"]
    skipped_exec = [item for item in state.receipt["executed_tests"] if int(item.get("skipped_cases") or 0) > 0]
    missing_requested = [
        req["id"] for req in state.receipt["requested_tests"]
        if req["id"] not in executed_by_id or executed_by_id[req["id"]].get("status") != "passed"
    ]
    blocking_gaps = list(state.scope_doc.get("blocking_gaps") or [])
    scope_closable = state.scope_doc.get("scope_closable") is True
    invalid_input_tasks = [
        t.get("task_id")
        for t in (state.scope_doc.get("task_input_set_digests") or [])
        if isinstance(t, dict) and t.get("valid_input_set") is not True
    ]

    if (
        state.pollution_detected
        or not state.receipt["requested_tests"]
        or not scope_closable
        or invalid_input_tasks
        or blocking_not_run
        or failed_exec
        or skipped_exec
        or missing_requested
        or blocking_gaps
        or state.challenge_failed
        or state.receipt["stop_loss"]["triggered"]
    ):
        _record_blocked_scope_execution(_owner,
            state, scope_closable, invalid_input_tasks, blocking_not_run, blocking_gaps, failed_exec, skipped_exec,
        )
        return False
    return True


def _record_blocked_scope_execution(
    _owner, state, scope_closable, invalid_input_tasks, blocking_not_run, blocking_gaps,
    failed_exec, skipped_exec,
):
    state.receipt["automated_scope_passed"] = False
    state.receipt["runtime_verified"] = False
    state.exit_code = 1
    if state.pollution_detected:
        state.receipt["status"] = "blocked"
        state.receipt["reason_code"] = "mutable_test_state_pollution_detected"
        state.receipt["reason"] = (
            f"Mutable snapshot state pollution detected during test execution ({state.polluted_test_id}); "
            "subsequent tests aborted to prevent state inheritance"
        )
    elif state.receipt["stop_loss"]["triggered"]:
        state.receipt["status"] = "blocked"
        state.receipt["reason_code"] = "deterministic_stop_loss"
        state.receipt["reason"] = (
            f"Stopped after deterministic failure ({state.receipt['stop_loss']['failed_prerequisite_id']}); "
            f"downstream tests not run: {state.receipt['stop_loss']['skipped_test_ids']}"
        )
    elif not scope_closable or invalid_input_tasks or blocking_not_run or blocking_gaps:
        state.receipt["status"] = "blocked"
        state.receipt["reason_code"] = "incomplete_scope"
        state.receipt["reason"] = (
            f"Scope not closable (scope_closable={scope_closable}, invalid_inputs={invalid_input_tasks}), "
            f"blocking unexecuted/pending obligations ({len(blocking_not_run)}), "
            f"or scope gaps ({len(blocking_gaps)}) prevent PASS"
        )
    elif state.challenge_failed and not failed_exec:
        state.receipt["status"] = "failed"
        state.receipt["reason_code"] = "challenge_input_failed"
        state.receipt["reason"] = "Disconnected input challenge was not demonstrated by a test assertion"
    else:
        # Inspect specific failure cause for clear diagnostics.
        first_fail = failed_exec[0] if failed_exec else None
        if first_fail and first_fail.get("kind") == "static-wiring":
            state.receipt["status"] = "failed"
            state.receipt["reason_code"] = "static_wiring_failed"
            state.receipt["reason"] = "Static scene/adapter wiring verification failed"
        elif first_fail and first_fail.get("input_authenticity", {}).get("checked") and not first_fail["input_authenticity"]["valid"]:
            state.receipt["status"] = "failed"
            state.receipt["reason_code"] = "input_authenticity_failed"
            state.receipt["reason"] = f"Input authenticity check failed for {first_fail['id']}: {first_fail['input_authenticity']['reason']}"
        else:
            state.receipt["status"] = "blocked" if skipped_exec else "failed"
            state.receipt["reason_code"] = "test_failed"
            state.receipt["reason"] = f"Required test(s) failed or unverified: {[x['id'] for x in failed_exec]}"


def _record_passed_scope_execution(_owner, state):
    state.receipt["automated_scope_passed"] = True
    executed_runtime_tests = [
        item for item in state.receipt["executed_tests"]
        if item.get("kind") in {"dotnet", "gdunit"} and item.get("status") == "passed"
    ]
    if state.receipt["environment"]["protocol_fixture_only"]:
        state.receipt["status"] = "passed_protocol_fixture_only"
        state.receipt["reason_code"] = "protocol_fixture_only"
        state.receipt["reason"] = (
            "All requested automated checks passed under protocol fixture only; "
            "runtime_verified remains false (does not certify real Godot gameplay)"
        )
        state.receipt["runtime_verified"] = False
    elif len(executed_runtime_tests) == 0:
        state.receipt["status"] = "passed_non_runtime_only"
        state.receipt["reason_code"] = "non_runtime_only"
        state.receipt["reason"] = (
            "All requested non-runtime checks passed, but zero dotnet/gdunit runtime tests executed; "
            "runtime_verified remains false"
        )
        state.receipt["runtime_verified"] = False
        exclusions = list(state.receipt["environment"].get("unverified_exclusions") or [])
        exclusions.append("non_runtime_only: zero dotnet/gdunit runtime tests executed")
        state.receipt["environment"]["unverified_exclusions"] = exclusions
    else:
        state.receipt["status"] = "passed"
        state.receipt["reason_code"] = "ok"
        state.receipt["reason"] = "All requested automated checks in VerificationScope passed"
        state.receipt["runtime_verified"] = True
    state.exit_code = 0
