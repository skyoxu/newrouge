"""Observability aggregate event."""

from __future__ import annotations


def _select_observability_event_id(
    _owner,
    event_id,
    raw_event,
    operation_or_run_id,
    scope_or_flow_id,
    stage,
    attempt,
    event_type,
    status,
    original_locator,
    return_stage,
    termination_reason,
):
    if event_id is not None and event_id.strip():
        eid = event_id.strip()
    elif raw_event is not None:
        eid = _owner.canonical_event_id(raw_event)
    else:
        eid = _owner.canonical_event_id({
            "operation_or_run_id": operation_or_run_id,
            "scope_or_flow_id": scope_or_flow_id,
            "stage": stage,
            "attempt": attempt,
            "event_type": event_type,
            "status": status,
            "original_locator": original_locator.get("path"),
            "return_stage": return_stage,
            "termination_reason": termination_reason,
        })
    return eid


def _record_observed_event_timing(
    _owner,
    self,
    observed_active_elapsed_seconds,
    include_in_active_elapsed_sum,
    original_locator,
    eid,
    paused_or_wall_clock_seconds,
    operation_or_run_id,
    stage,
):
    measured = _owner._finite_nonneg_float(observed_active_elapsed_seconds)
    if measured is not None:
        if include_in_active_elapsed_sum:
            self.active_elapsed_sum = round(self.active_elapsed_sum + measured, 4)
        self.measured_event_count += 1
        active_val: float | str = measured
    else:
        self.unmeasured_event_count += 1
        active_val = "unknown"
        self.add_data_gap({
            "kind": "unmeasured_active_elapsed",
            "locator": original_locator.get("path"),
            "reason_code": _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD.value,
            "detail": f"event {eid} has unmeasured observed_active_elapsed_seconds",
        })

    wall_val: float | str = _owner._finite_nonneg_float(paused_or_wall_clock_seconds)
    if wall_val is None:
        wall_val = "unknown"
    else:
        self.wall_clock_spans.append({
            "event_id": eid,
            "operation_or_run_id": operation_or_run_id,
            "stage": stage,
            "paused_or_wall_clock_seconds": wall_val,
            "is_active_elapsed": False,
            "original_locator": original_locator,
        })
    return measured, active_val, wall_val


def _build_observability_event_record(
    _owner,
    eid,
    operation_or_run_id,
    scope_or_flow_id,
    stage,
    attempt,
    task_id,
    event_type,
    status,
    executor,
    original_locator,
    active_val,
    wall_val,
    actual_dispatch_count,
    build_prewarm_summary,
    reuse_refs,
    return_stage,
    termination_reason,
    include_in_active_elapsed_sum,
    measured,
):
    bp = build_prewarm_summary or {
        "dotnet_build_executed": 0,
        "dotnet_build_reused": 0,
        "godot_prewarm_executed": 0,
        "godot_prewarm_reused": 0,
    }
    safe_disp = _owner._positive_or_zero_int(actual_dispatch_count) or 0
    event_obj = {
        "event_id": eid,
        "operation_or_run_id": operation_or_run_id,
        "scope_or_flow_id": scope_or_flow_id,
        "stage": stage,
        "attempt": attempt,
        "task_id": None if (task_id is None or isinstance(task_id, bool)) else str(task_id),
        "event_type": event_type,
        "status": status,
        "executor": {
            "producer": executor.get("producer"),
            "runner": executor.get("runner"),
            "consumer": executor.get("consumer"),
        },
        "original_locator": original_locator,
        "observed_active_elapsed_seconds": active_val,
        "paused_or_wall_clock_seconds": wall_val,
        "actual_dispatch_count": safe_disp,
        "build_prewarm_summary": dict(bp),
        "duplicate_test_executions": [],
        "reuse_refs": list(reuse_refs or []),
        "return_stage": return_stage,
        "termination_reason": termination_reason,
    }
    if not include_in_active_elapsed_sum and measured is not None:
        event_obj["elapsed_rollup_of_dispatches"] = True
    return event_obj


def _record_event_rework(
    _owner,
    self,
    return_stage,
    stage,
    reason_code,
    termination_reason,
    defect_class,
    raw_event,
    task_id,
    scope_or_flow_id,
    operation_or_run_id,
    eid,
    original_locator,
    status,
    attempt,
    failed_step,
    issue_count,
):
    if return_stage:
        self.rework_returns.append({
            "from_stage": stage,
            "return_stage": str(return_stage),
            "reason_code": reason_code or termination_reason,
            "defect_class": defect_class or (raw_event or {}).get("defect_class"),
            "entity_id": str(task_id or scope_or_flow_id or operation_or_run_id or eid),
            "original_locator": original_locator,
        })

    if status.lower() in ("fail", "failed", "blocked", "stopped", "error", "indeterminate"):
        key_entity = str(task_id or scope_or_flow_id or operation_or_run_id or "")
        if key_entity:
            self._attempt_history.setdefault((key_entity, stage), []).append({
                "attempt": attempt,
                "reason_code": reason_code or termination_reason or status,
                "failed_step": failed_step or "",
                "issue_count": issue_count,
                "locator": original_locator.get("path"),
            })


def _aggregate_add_event(
    _owner,
    self,
    raw_event,
    event_id,
    operation_or_run_id,
    scope_or_flow_id,
    stage,
    attempt,
    event_type,
    status,
    executor,
    original_locator,
    observed_active_elapsed_seconds,
    paused_or_wall_clock_seconds,
    actual_dispatch_count,
    build_prewarm_summary,
    reuse_refs,
    return_stage,
    termination_reason,
    task_id,
    failed_step,
    reason_code,
    issue_count,
    defect_class,
    include_in_active_elapsed_sum,
):
    if not self.matches_filters(
        operation_or_run_id=operation_or_run_id,
        scope_or_flow_id=scope_or_flow_id,
        stage=stage,
        task_id=task_id,
    ):
        return False

    eid = _select_observability_event_id(_owner,
        event_id, raw_event, operation_or_run_id, scope_or_flow_id, stage, attempt, event_type, status, original_locator, return_stage, termination_reason,
    )

    if eid in self._seen_event_ids:
        self.deduplicated_duplicate_events_count += 1
        return False
    self._seen_event_ids.add(eid)

    measured, active_val, wall_val = _record_observed_event_timing(_owner,
        self, observed_active_elapsed_seconds, include_in_active_elapsed_sum, original_locator, eid, paused_or_wall_clock_seconds, operation_or_run_id, stage,
    )
    event_obj = _build_observability_event_record(_owner,
        eid, operation_or_run_id, scope_or_flow_id, stage, attempt, task_id, event_type, status, executor, original_locator, active_val, wall_val, actual_dispatch_count, build_prewarm_summary, reuse_refs, return_stage, termination_reason, include_in_active_elapsed_sum, measured,
    )
    self.events.append(event_obj)

    _record_event_rework(_owner,
        self, return_stage, stage, reason_code, termination_reason, defect_class, raw_event, task_id, scope_or_flow_id, operation_or_run_id, eid, original_locator, status, attempt, failed_step, issue_count,
    )
    return True
