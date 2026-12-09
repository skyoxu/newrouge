"""Observability coverage commit."""

from __future__ import annotations


def _record_coverage_receipt_event(_owner, agg, data, run_id, scope_id, flow_id, rel, sha, obs_disp, bp_local, reuse_refs):
    newly_added = agg.add_event(
        raw_event=None,
        operation_or_run_id=run_id,
        scope_or_flow_id=flow_id or scope_id,
        stage="flow_verify",
        attempt=_owner._normalize_attempt(data.get("attempt"), default=1),
        event_type="mvg_coverage_receipt",
        status=str(data.get("status") or "unknown"),
        executor={
            "producer": "b-route-scope-runner",
            "runner": (data.get("environment") or {}).get("runner") if isinstance(data.get("environment"), dict) else "run-mvg-acceptance",
            "consumer": "b-route-completion-verdict",
        },
        original_locator=_owner._locator(rel, sha),
        observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
        paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
        actual_dispatch_count=obs_disp,
        build_prewarm_summary=bp_local,
        reuse_refs=reuse_refs,
        termination_reason=data.get("reason") or data.get("reason_code"),
        task_id=data.get("task_id"),
        reason_code=data.get("reason_code") if isinstance(data.get("reason_code"), str) else None,
    )
    return newly_added


def _commit_coverage_receipt_observations(
    _owner,
    agg,
    data,
    run_id,
    scope_id,
    rel,
    sha,
    pending_conflicts,
    pending_runtime_reuse,
    bp_local,
    pending_tests,
    res_disp,
    obs_disp,
):
    agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=scope_id or run_id)
    agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=scope_id or run_id)
    for cdiag in pending_conflicts:
        agg.has_hard_conflict = True
        agg.add_diagnostic(cdiag)

    sl = data.get("stop_loss")
    if isinstance(sl, dict) and sl.get("triggered") is True:
        agg.stop_loss["deterministic_stop_loss"].append({
            "entity_id": scope_id or run_id,
            "locator": rel,
            "source": sl.get("source"),
            "signals": sl.get("signals") or [],
            "failed_prerequisite_id": sl.get("failed_prerequisite_id"),
            "skipped_test_ids": sl.get("skipped_test_ids") or [],
        })

    for k, v in bp_local.items():
        agg.build_prewarm_summary[k] += v
    agg.runtime_build_and_test_reuse.extend(pending_runtime_reuse)
    for snap, selector, is_reused in pending_tests:
        slot = agg._test_executions.setdefault((snap, selector), {
            "fresh_execution_count": 0,
            "reused_skip_count": 0,
            "run_ids": set(),
            "locators": set(),
        })
        slot["run_ids"].add(run_id)
        slot["locators"].add(rel)
        if is_reused:
            slot["reused_skip_count"] += 1
        else:
            slot["fresh_execution_count"] += 1

    if res_disp is not None:
        agg.reserved_budget_entries.append({
            "run_id": run_id,
            "family": "mvg-acceptance",
            "reserved_request_budget": res_disp,
            "logical_reserved_calls": res_disp,
            "observed_actual_dispatches": obs_disp,
            "reserved_only_not_dispatched": max(0, res_disp - obs_disp),
            "original_locator": _owner._locator(rel, sha),
        })
    if obs_disp > 0:
        agg.observed_actual_dispatches += obs_disp
