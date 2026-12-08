"""Observability report inputs."""

from __future__ import annotations

from pathlib import Path


def _validate_observability_report_filters(_owner, root, operation_id, run_id, scope_id, flow_id, stage, task_id):
    root_path = _owner._validate_root(root)
    f_op = _owner._validate_filter("operation_id", operation_id)
    f_run = _owner._validate_filter("run_id", run_id)
    f_scope = _owner._validate_filter("scope_id", scope_id)
    f_flow = _owner._validate_filter("flow_id", flow_id)
    f_stage = _owner._validate_filter("stage", stage)
    f_task = _owner._validate_filter("task_id", str(task_id) if type(task_id) is int else task_id)
    return root_path, {"operation_id": f_op, "run_id": f_run, "scope_id": f_scope, "flow_id": f_flow, "stage": f_stage, "task_id": f_task}


def _validate_explicit_observability_inputs(_owner, root_path, events_logs, verdict_or_scope_refs):
    validated_events_logs: list[tuple[Path, str]] = []
    seen_ev_rels: set[str] = set()
    for raw_ev in events_logs or []:
        ev_path, ev_rel = _owner._safe_rel_path(root_path, raw_ev, field="events_log", allow_logs=True)
        if not ev_rel.lower().endswith(".jsonl"):
            raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, "events_log",
                         "repository-relative .jsonl path", ev_rel, ev_rel)
        if ev_rel not in seen_ev_rels:
            seen_ev_rels.add(ev_rel)
            validated_events_logs.append((ev_path, ev_rel))

    validated_verdict_refs: list[tuple[Path, str]] = []
    seen_vr_rels: set[str] = set()
    for raw_vr in verdict_or_scope_refs or []:
        vr_path, vr_rel = _owner._safe_rel_path(root_path, raw_vr, field="verdict_ref", allow_logs=True)
        if not vr_rel.lower().endswith(".json"):
            raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, "verdict_ref",
                         "repository-relative .json path", vr_rel, vr_rel)
        if vr_rel not in seen_vr_rels:
            seen_vr_rels.add(vr_rel)
            validated_verdict_refs.append((vr_path, vr_rel))
    return validated_events_logs, validated_verdict_refs


def _observe_report_evidence(_owner, agg, validated_events_logs, validated_verdict_refs):
    _owner._scan_3a_sources(agg)
    _owner._scan_3b_planning_runs(agg)
    _owner._scan_governed_operations(agg)
    _owner._scan_chapter6_and_runtime(agg)
    _owner._scan_mvg_acceptance(agg)

    for ev_path, ev_rel in validated_events_logs:
        if not _owner.os.path.lexists(ev_path):
            agg.add_diagnostic(_owner._make_diag(
                _owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH, ev_rel,
                "existing .jsonl events log", "missing", ev_rel,
                original_locator=_owner._locator(ev_rel, None),
            ))
            agg.add_data_gap({"kind": "missing_events_log", "locator": ev_rel, "reason_code": _owner.codec.ReasonCode.FILE_NOT_FOUND.value, "detail": "file not found"})
        else:
            _owner._ingest_events_jsonl(agg, ev_path)

    for vr_path, vr_rel in validated_verdict_refs:
        _owner._ingest_verdict_or_scope_ref(agg, vr_path, vr_rel)

    # Compute duplicate fresh test executions and attach per-event as well as top-level!
    duplicate_test_executions = agg.compute_duplicate_test_executions()
    if duplicate_test_executions:
        for ev in agg.events:
            ev_path_str = (ev.get("original_locator") or {}).get("path")
            if ev_path_str:
                ev["duplicate_test_executions"] = [
                    dup for dup in duplicate_test_executions if ev_path_str in dup["locators"]
                ]
    return duplicate_test_executions
