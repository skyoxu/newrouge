"""Observability chapter6 scan."""

from __future__ import annotations


def _observe_chapter6_task_run(_owner, agg, rdir):
    if not (rdir.name.startswith("sc-review-pipeline-task-") or rdir.name.startswith("sc-needs-fix-fast-task-")):
        return
    m = _owner.re.search(r"-task-(\d+)", rdir.name)
    dir_task_id = m.group(1) if m else None
    if agg.filter_task_id and dir_task_id != agg.filter_task_id:
        return

    summary_path = rdir / "summary.json"
    marathon_path = rdir / "marathon-state.json"
    ctx_path = rdir / "execution-context.json"
    summary, sum_sha, sum_rel = _owner._read_strict_json(agg, summary_path) if _owner.os.path.lexists(summary_path) else (None, None, "")
    marathon, mar_sha, mar_rel = _owner._read_strict_json(agg, marathon_path) if _owner.os.path.lexists(marathon_path) else (None, None, "")
    ctx, _ctx_sha, _ctx_rel = _owner._read_strict_json(agg, ctx_path) if _owner.os.path.lexists(ctx_path) else (None, None, "")

    primary = summary or marathon or ctx
    if not isinstance(primary, dict):
        return
    primary_rel = sum_rel if summary is not None else (mar_rel if marathon is not None else _owner._rel_posix(agg.root, ctx_path))
    primary_sha = sum_sha if summary is not None else mar_sha
    rid = str(primary.get("run_id") or rdir.name)
    tid_raw = primary.get("task_id") if primary.get("task_id") is not None else dir_task_id
    tid = None if (tid_raw is None or isinstance(tid_raw, bool)) else str(tid_raw)
    sf = primary.get("flow_id") or primary.get("scope_id")
    sf_str = str(sf) if isinstance(sf, str) else None

    if not agg.matches_filters(operation_or_run_id=rid, scope_or_flow_id=sf_str, stage="6", task_id=tid):
        return

    resume_cnt = _owner._positive_or_zero_int(marathon.get("resume_count")) if isinstance(marathon, dict) else None
    attempt_val = _owner._normalize_attempt(
        primary.get("attempt"),
        default=(resume_cnt + 1) if resume_cnt is not None else 1,
    )
    newly_added = agg.add_event(
        raw_event=None,
        operation_or_run_id=rid,
        scope_or_flow_id=sf_str,
        stage="6",
        attempt=attempt_val,
        event_type=str(primary.get("cmd") or ("needs_fix_fast" if "needs-fix-fast" in rdir.name else "sc_review_pipeline")),
        status=str(primary.get("status") or "unknown"),
        executor={"producer": "chapter6-local", "runner": primary.get("runner"), "consumer": "chapter6-recovery"},
        original_locator=_owner._locator(primary_rel, primary_sha),
        observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(primary),
        paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(primary),
        return_stage=primary.get("return_stage") if isinstance(primary.get("return_stage"), str) else None,
        termination_reason=primary.get("reason") or primary.get("stop_reason") or primary.get("reason_code"),
        task_id=tid,
        failed_step=str(primary.get("failed_step") or "") or None,
        reason_code=str(primary.get("reason_code") or primary.get("reason") or "") or None,
        issue_count=_owner._positive_or_zero_int(primary.get("issue_count")),
    )
    if newly_added:
        for src, src_rel, src_sha in ((summary, sum_rel, sum_sha), (marathon, mar_rel, mar_sha), (ctx, _ctx_rel, _ctx_sha)):
            if isinstance(src, dict):
                agg.ingest_payload_diagnostics(src, rel=src_rel, sha=src_sha, entity=tid or rid)
                agg.inspect_quality_floor(src, rel=src_rel, sha=src_sha, entity=tid or rid)
                rsn = str(src.get("reason") or src.get("stop_reason") or "")
                if rsn.startswith("rerun_blocked:"):
                    agg.stop_loss["rerun_guard"].append({"entity_id": tid or rid, "locator": src_rel, "detail": rsn})

    re_path = rdir / "run-events.jsonl"
    if _owner.os.path.lexists(re_path):
        _owner._ingest_events_jsonl(agg, re_path, default_stage="6", default_run_id=rid, default_task_id=tid)


def _scan_chapter6_run_folders(_owner, agg, ci_root):
    for date_dir in _owner._safe_children(ci_root, agg, dirs_only=True, limit=_owner.MAX_LOG_DATES):
        if not _owner._DATE_DIR_RE.fullmatch(date_dir.name):
            continue
        for rdir in _owner._safe_children(date_dir, agg, dirs_only=True, limit=_owner.MAX_OPERATION_DIRS):
            _observe_chapter6_task_run(_owner, agg, rdir)


def _scan_project_health_runtime_logs(_owner, agg, ci_root):
    rt_dir = ci_root / "project-health-knowledge" / "runtime"
    for rfile in _owner._safe_children(rt_dir, agg, files_only=True, limit=_owner.MAX_PLANNER_RUN_DIRS, sort_by_mtime_desc=True):
        if not rfile.name.endswith(".json") or rfile.name == "latest.json":
            continue
        data, sha, rel = _owner._read_strict_json(agg, rfile)
        if data is None:
            continue
        rid = str(data.get("run_id") or rfile.stem)
        sf = data.get("flow_id") or data.get("scope_id")
        sf_str = str(sf) if isinstance(sf, str) else None
        if not agg.matches_filters(operation_or_run_id=rid, scope_or_flow_id=sf_str, stage="6", task_id=data.get("task_id")):
            continue
        newly_added = agg.add_event(
            raw_event=None,
            operation_or_run_id=rid,
            scope_or_flow_id=sf_str,
            stage="6",
            attempt=_owner._normalize_attempt(data.get("attempt"), default=1),
            event_type="project_health_runtime",
            status=str(data.get("status") or "unknown"),
            executor={"producer": "project-health-runtime", "runner": data.get("runner"), "consumer": "knowledge-backlink"},
            original_locator=_owner._locator(rel, sha),
            observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
            paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
            termination_reason=data.get("reason") or data.get("reason_code"),
            task_id=data.get("task_id"),
        )
        if newly_added:
            agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=rid)
            agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=rid)


def _scan_chapter6_and_runtime(_owner, agg: _Aggregator) -> None:
    ci_root = agg.root / "logs" / "ci"

    _scan_chapter6_run_folders(_owner, agg, ci_root)
    _scan_project_health_runtime_logs(_owner, agg, ci_root)
