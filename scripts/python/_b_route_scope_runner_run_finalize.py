"""Scope runner run finalize."""

from __future__ import annotations


def _finalize_scope_run(_owner, state, _emit_event):
    manual_pending, not_run_future, not_run_blocking = _summarize_scope_run(_owner, state, _emit_event)
    # Append honest unverified exclusions for manual/future/not_run obligations.
    exclusions = list(state.receipt["environment"].get("unverified_exclusions") or [])
    if manual_pending > 0 and not any("manual_obligations_pending" in e for e in exclusions):
        exclusions.append(f"manual_obligations_pending:{manual_pending} human verification checks remain manual_pending")
    if not_run_future > 0 and not any("out_of_scope_future" in e for e in exclusions):
        exclusions.append(f"out_of_scope_future:{not_run_future} future obligations are outside current delivery")
    if not_run_blocking > 0 and not any("not_run_blocking" in e for e in exclusions):
        exclusions.append(f"not_run_blocking:{not_run_blocking} requested obligations did not run")
    state.receipt["environment"]["unverified_exclusions"] = exclusions
    state.receipt["finished_at"] = _owner._now()
    _owner._seal_receipt(state.receipt)

    receipt_path = state.out / "coverage-receipt.json"
    _owner._write_json(receipt_path, state.receipt)
    state.summary.update({
        "status": state.receipt["status"],
        "reason_code": state.receipt["reason_code"],
        "reason": state.receipt["reason"],
        "runtime_verified": state.receipt["runtime_verified"],
        "automated_scope_passed": state.receipt["automated_scope_passed"],
        "scope_id": state.receipt["scope_id"],
        "input_set_digest": state.receipt["input_set_digest"],
        "receipt_id": state.receipt["receipt_id"],
        "manifest": state.receipt["manifest"],
        "manifest_sha256": state.receipt["manifest_sha256"],
        "source_revision": state.receipt["source_revision"],
        "snapshot_digest": state.receipt["snapshot_digest"],
        "workspace_dirty": state.receipt["workspace_dirty"],
        "execution_strategy_used": state.receipt["execution_strategy_used"],
        "superset_executed": state.receipt["superset_executed"],
        "selective_execution_claimed": state.receipt["selective_execution_claimed"],
        "superset_extra_tests": state.receipt["superset_extra_tests"],
        "protocol_fixture_only": state.receipt["environment"]["protocol_fixture_only"],
        "build_artifacts": state.receipt["build_artifacts"],
        "reuse_summary": state.receipt["reuse_summary"],
        "reuse_rejections": state.receipt["reuse_rejections"],
        "state_isolation": state.receipt["state_isolation"],
        "metrics": state.receipt["metrics"],
        "events_log_path": state.receipt["events_log_path"],
        "coverage_receipt_path": str(receipt_path),
        "coverage_receipt": state.receipt,
        "finished_at": state.receipt["finished_at"],
    })
    return state.exit_code, state.summary, state.receipt


def _summarize_scope_run(_owner, state, _emit_event):
    state.receipt["evidence_tiers"] = _owner._build_evidence_tiers_summary(
        state.receipt["executed_tests"], state.receipt["not_run"], state.receipt["manual_obligations"]
    )
    req_count = len(state.receipt["requested_tests"])
    exec_list = state.receipt["executed_tests"]
    passed_count = sum(1 for item in exec_list if item.get("status") == "passed")
    failed_count = sum(1 for item in exec_list if item.get("status") != "passed")
    skipped_cases = sum(int(item.get("skipped_cases") or 0) for item in exec_list)
    not_run_blocking = sum(1 for item in state.receipt["not_run"] if item.get("blocking_current_delivery"))
    not_run_future = sum(1 for item in state.receipt["not_run"] if not item.get("blocking_current_delivery"))
    manual_pending = len(state.receipt["manual_obligations"])
    reused_items = [item for item in exec_list if item.get("reused")]
    fresh_items = [item for item in exec_list if not item.get("reused")]
    flow_links = sum(len(item.get("referencing_flow_ids") or []) for item in exec_list)

    _emit_event({
        "event_type": "mvg_run_completed",
        "scope_id": state.receipt["scope_id"],
        "snapshot_digest": state.receipt["snapshot_digest"],
        "status": state.receipt["status"],
        "reason_code": state.receipt["reason_code"],
        "automated_scope_passed": state.receipt["automated_scope_passed"],
        "runtime_verified": state.receipt["runtime_verified"],
        "reused_test_ids": sorted(item["id"] for item in reused_items),
        "freshly_executed_test_ids": sorted(item["id"] for item in fresh_items),
    })

    state.receipt["coverage_summary"] = {
        "requested_count": req_count,
        "executed_count": len(exec_list),
        "unique_executed_test_count": len(exec_list),
        "freshly_executed_count": len(fresh_items),
        "reused_test_count": len(reused_items),
        "referencing_flow_link_count": flow_links,
        "flow_count_inflation_prevented": True,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "skipped_count": skipped_cases,
        "not_run_blocking_count": not_run_blocking,
        "not_run_future_count": not_run_future,
        "manual_pending_count": manual_pending,
        "all_requested_automated_passed": bool(state.receipt["automated_scope_passed"]),
    }
    state.receipt["reuse_summary"] = {
        "unique_executed_test_count": len(exec_list),
        "freshly_executed_count": len(fresh_items),
        "reused_test_count": len(reused_items),
        "reused_test_ids": sorted(item["id"] for item in reused_items),
        "freshly_executed_test_ids": sorted(item["id"] for item in fresh_items),
        "build_reuse_count": state.build_reuses,
        "rejection_count": len(state.receipt["reuse_rejections"]),
        "events_emitted": state.events_emitted,
        "events_deduplicated": state.events_deduplicated,
        "build_reuse_implies_test_pass": False,
        "manual_satisfied_by_machine_reuse": False,
        "planning_adoption_interchangeable": False,
    }
    state.receipt["metrics"] = {
        "observed_elapsed_seconds": round(state.observed_elapsed, 4),
        "total_run_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - state.run_started_mono), 4),
        "missed_build_elapsed_seconds": round(state.missed_build_elapsed, 4),
        "reserved_dispatches": state.reserved_dispatches,
        "observed_dispatches": state.observed_dispatches,
        "reused_dispatches": state.reused_dispatches,
        "build_reuses": state.build_reuses,
        "reserved_budget_claimed_as_savings": False,
        "speedup_or_cost_gate_enforced": False,
    }
    return manual_pending, not_run_future, not_run_blocking


def _emit_scope_run_event(_owner, state, payload):
    if state.events_path is None:
        return
    appended = _owner.evidence_reuse.append_deduplicated_event(state.events_path, payload)
    if appended:
        state.events_emitted += 1
    else:
        state.events_deduplicated += 1
