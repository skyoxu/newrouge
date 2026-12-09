"""Observability planning dispatch emit."""

from __future__ import annotations


def _record_measured_planning_dispatch(_owner, agg, family, run_id, scope_id, dkey, sources, eff_payload, eff_sha, eff_rel):
    run_actual_dispatches = 0
    run_has_measured = False
    d_elapsed = _owner._active_elapsed_from_payload(eff_payload)
    newly_added = agg.add_event(
        raw_event=None,
        event_id=eff_payload.get("event_id") if isinstance(eff_payload.get("event_id"), str) else None,
        operation_or_run_id=run_id,
        scope_or_flow_id=scope_id,
        stage="3B",
        attempt=_owner._normalize_attempt(
            eff_payload.get("attempt") if eff_payload.get("attempt") is not None else eff_payload.get("number"),
            default=1,
        ),
        event_type="3b_model_dispatch",
        status=str(eff_payload.get("status") or "ok"),
        executor={
            "producer": family,
            "runner": eff_payload.get("runner") or eff_payload.get("model") or eff_payload.get("provider"),
            "consumer": "3b-coordinator",
        },
        original_locator=_owner._locator(eff_rel, eff_sha),
        observed_active_elapsed_seconds=d_elapsed,
        paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(eff_payload),
        actual_dispatch_count=1,
        return_stage=eff_payload.get("return_stage") if isinstance(eff_payload.get("return_stage"), str) else None,
        termination_reason=eff_payload.get("termination_reason") or eff_payload.get("reason_code"),
    )
    if newly_added:
        agg.ingest_payload_diagnostics(eff_payload, rel=eff_rel, sha=eff_sha, entity=f"{run_id}:{dkey}")
        agg.record_model_estimates(eff_payload)
        run_actual_dispatches += 1
        agg.observed_actual_dispatches += 1
        if isinstance(d_elapsed, float):
            run_has_measured = True
        agg.correlated_dispatches.append({
            "run_id": run_id,
            "dispatch_key": dkey,
            "counted_as": 1,
            "dispatched": True,
            "correlated_sources": sources,
            "original_locator": _owner._locator(eff_rel, eff_sha),
        })
    return run_actual_dispatches, run_has_measured


def _record_planning_run_summary(
    _owner,
    agg,
    family,
    run_id,
    scope_id,
    run_data,
    run_rel,
    run_sha,
    logical_reserved_count,
    reserved_budget_ceiling,
    run_actual_dispatches,
    run_reserved_only,
    run_has_measured,
    receipts_by_key,
    reservations_by_key,
):
    extra_reserved = max(0, logical_reserved_count - run_actual_dispatches - run_reserved_only)
    if extra_reserved > 0:
        run_reserved_only += extra_reserved
        agg.reserved_only_not_dispatched += extra_reserved

    if reserved_budget_ceiling is not None or logical_reserved_count > 0:
        agg.reserved_budget_entries.append({
            "run_id": run_id,
            "family": family,
            "reserved_request_budget": reserved_budget_ceiling if reserved_budget_ceiling is not None else logical_reserved_count,
            "logical_reserved_calls": logical_reserved_count,
            "observed_actual_dispatches": run_actual_dispatches,
            "reserved_only_not_dispatched": run_reserved_only,
            "original_locator": _owner._locator(run_rel, run_sha),
        })

    if isinstance(run_data, dict):
        run_elapsed = _owner._active_elapsed_from_payload(run_data)
        fallback_disp = 0 if (receipts_by_key or reservations_by_key) else (_owner._positive_or_zero_int(run_data.get("dispatches_used")) or 0)
        newly_run = agg.add_event(
            raw_event=None,
            operation_or_run_id=run_id,
            scope_or_flow_id=scope_id,
            stage="3B",
            attempt=_owner._normalize_attempt(run_data.get("attempt"), default=1),
            event_type=f"{family}_run",
            status=str(run_data.get("selection_status") or run_data.get("status") or run_data.get("phase") or "unknown"),
            executor={"producer": family, "runner": run_data.get("runner"), "consumer": "b-route-adoption"},
            original_locator=_owner._locator(run_rel, run_sha),
            observed_active_elapsed_seconds=run_elapsed,
            paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(run_data),
            actual_dispatch_count=fallback_disp,
            return_stage=run_data.get("return_stage") if isinstance(run_data.get("return_stage"), str) else None,
            termination_reason=run_data.get("selection_block_reason") or run_data.get("termination_reason") or run_data.get("reason_code"),
            # Never double-sum run.json roll-up elapsed time on top of per-dispatch receipts!
            include_in_active_elapsed_sum=not run_has_measured,
        )
        if newly_run and fallback_disp > 0:
            agg.observed_actual_dispatches += fallback_disp
