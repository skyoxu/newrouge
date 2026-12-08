"""Observability evidence scan."""

from __future__ import annotations

from pathlib import Path


def _scan_mvg_acceptance(_owner, agg: _Aggregator) -> None:
    acc_root = agg.root / "logs" / "ci" / "mvg-acceptance"
    if agg.filter_run_id and _owner._is_safe_fs_segment(agg.filter_run_id):
        cand = acc_root / agg.filter_run_id
        try:
            _owner._check_ancestors_no_reparse(agg.root, cand)
            run_dirs = [cand] if _owner.os.path.lexists(cand) else []
        except ValueError as exc:
            rel = _owner._rel_posix(agg.root, cand)
            agg.add_diagnostic(_owner._make_diag(
                _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
                "directory without symlink or reparse point", str(exc)[:200], rel,
                original_locator=_owner._locator(rel, None),
            ))
            run_dirs = []
    else:
        run_dirs = _owner._safe_children(acc_root, agg, dirs_only=True, limit=_owner.MAX_PLANNER_RUN_DIRS, sort_by_mtime_desc=True)

    for rdir in run_dirs:
        receipt_path = rdir / "coverage-receipt.json"
        if _owner.os.path.lexists(receipt_path):
            _owner._ingest_coverage_receipt(agg, receipt_path)
            continue
        summary_path = rdir / "summary.json"
        if _owner.os.path.lexists(summary_path):
            data, sha, rel = _owner._read_strict_json(agg, summary_path)
            if data is None:
                continue
            rid = str(data.get("run_id") or rdir.name)
            sf = data.get("flow_id") or data.get("scope_id")
            sf_str = str(sf) if isinstance(sf, str) else None
            if not agg.matches_filters(operation_or_run_id=rid, scope_or_flow_id=sf_str, stage="flow_verify", task_id=data.get("task_id")):
                continue
            newly_added = agg.add_event(
                raw_event=None,
                operation_or_run_id=rid,
                scope_or_flow_id=sf_str,
                stage="flow_verify",
                attempt=_owner._normalize_attempt(data.get("attempt"), default=1),
                event_type="mvg_acceptance_summary",
                status=str(data.get("status") or "unknown"),
                executor={"producer": "run-mvg-acceptance", "runner": "mvg-runner", "consumer": "b-route-completion-verdict"},
                original_locator=_owner._locator(rel, sha),
                observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
                paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
                termination_reason=data.get("reason") or data.get("reason_code"),
                task_id=data.get("task_id"),
            )
            if newly_added:
                agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=rid)
                agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=rid)


def _ingest_events_jsonl(
    _owner,
    agg: _Aggregator,
    path: Path,
    *,
    default_stage: str,
    default_run_id: str | None,
    default_task_id: str | None,
) -> None:
    rows, sha, rel = _owner._read_strict_jsonl(agg, path)
    loc = _owner._locator(rel, sha)
    for _line_no, ev in rows:
        et = str(ev.get("event_type") or "stage_event")
        stage = str(ev.get("stage") or (
            "milestone_verify" if et == "completion_verdict_evaluated" and ev.get("level") == "milestone"
            else "flow_verify" if et in ("completion_verdict_evaluated", "mvg_run_completed", "test_executed", "test_reused")
            else "planning_page" if et == "b_route_page_stage_action"
            else default_stage
        ))
        op_or_run = str(ev.get("operation_id") or ev.get("run_id") or default_run_id or path.stem)
        scope_or_flow = ev.get("flow_id") or ev.get("scope_id")
        sf_str = str(scope_or_flow) if scope_or_flow is not None else None
        task_val = ev.get("task_id") if ev.get("task_id") is not None else default_task_id
        attempt = _owner._normalize_attempt(
            ev.get("attempt") if ev.get("attempt") is not None else ev.get("attempt_id"),
            default=1,
        )
        disp = _owner._first_nonneg_int(ev.get("actual_dispatch_count"), ev.get("observed_dispatches")) or 0

        # Gate ALL counter, diagnostics, estimates & quality-floor mutations on filter match + event_id dedup!
        newly_added = agg.add_event(
            raw_event=ev,
            event_id=ev.get("event_id") if isinstance(ev.get("event_id"), str) else None,
            operation_or_run_id=op_or_run,
            scope_or_flow_id=sf_str,
            stage=stage,
            attempt=attempt,
            event_type=et,
            status=str(ev.get("status") or ev.get("verdict_status") or ("ok" if ev.get("ok") else "blocked" if ev.get("ok") is False else "recorded")),
            executor={
                "producer": ev.get("producer") or et,
                "runner": ev.get("runner") or ev.get("action"),
                "consumer": ev.get("consumer") or "observability",
            },
            original_locator=loc,
            observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(ev),
            paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(ev),
            actual_dispatch_count=disp,
            return_stage=ev.get("return_stage") if isinstance(ev.get("return_stage"), str) else None,
            termination_reason=ev.get("termination_reason") or ev.get("reason") or ev.get("reason_code"),
            task_id=task_val,
            failed_step=str(ev.get("failed_step") or "") or None,
            reason_code=ev.get("reason_code") if isinstance(ev.get("reason_code"), str) else None,
            issue_count=_owner._positive_or_zero_int(ev.get("issue_count")),
        )
        if not newly_added:
            continue
        if disp > 0:
            agg.observed_actual_dispatches += disp
        agg.ingest_payload_diagnostics(ev, rel=rel, sha=sha, entity=ev.get("entity_id") or op_or_run or rel)
        agg.inspect_quality_floor(ev, rel=rel, sha=sha, entity=sf_str or op_or_run or rel)
        agg.record_model_estimates(ev)


def _ingest_verdict_or_scope_ref(_owner, agg: _Aggregator, path: Path, rel: str) -> None:
    if not _owner.os.path.lexists(path):
        agg.add_diagnostic(_owner._make_diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH, rel,
            "existing verdict/scope/receipt/handoff JSON file", "missing", rel,
            original_locator=_owner._locator(rel, None),
        ))
        agg.add_data_gap({"kind": "missing_verdict_ref", "locator": rel, "reason_code": _owner.codec.ReasonCode.FILE_NOT_FOUND.value, "detail": "file not found"})
        return
    data, sha, _ = _owner._read_strict_json(agg, path)
    if data is None:
        return
    sv = str(data.get("schema_version") or "")
    if sv == "newrouge.b-route-execution-receipt.v1":
        _owner._ingest_coverage_receipt(agg, path)
        return
    ent = str(data.get("scope_id") or data.get("flow_id") or data.get("run_id") or rel)
    op_or_run = str(data.get("operation_id") or data.get("run_id") or ent)
    sf = data.get("flow_id") or data.get("scope_id")
    sf_str = str(sf) if isinstance(sf, str) and sf.strip() else None
    stage = "milestone_verify" if data.get("level") == "milestone" else "flow_verify"
    newly_added = agg.add_event(
        raw_event=None,
        operation_or_run_id=op_or_run,
        scope_or_flow_id=sf_str,
        stage=stage,
        attempt=_owner._normalize_attempt(data.get("attempt"), default=1),
        event_type=sv or "verdict_or_scope_artifact",
        status=str(data.get("verdict_status") or data.get("status") or ("ok" if data.get("ok") else "blocked")),
        executor={"producer": sv or "verdict", "runner": None, "consumer": "observability"},
        original_locator=_owner._locator(rel, sha),
        observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
        paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
        return_stage=data.get("return_stage") if isinstance(data.get("return_stage"), str) else None,
        termination_reason=data.get("reason") or data.get("reason_code"),
        task_id=data.get("task_id"),
        reason_code=data.get("reason_code") if isinstance(data.get("reason_code"), str) else None,
    )
    if not newly_added:
        return
    agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=ent)
    agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=ent)
