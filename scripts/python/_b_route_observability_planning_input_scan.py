"""Observability planning input scan."""

from __future__ import annotations


def _observe_planning_input_evidence(_owner, agg, ci_root):
    pi_root = ci_root / "b-route-planning-input"
    if agg.filter_run_id and _owner._is_safe_fs_segment(agg.filter_run_id):
        cand = pi_root / agg.filter_run_id
        try:
            _owner._check_ancestors_no_reparse(agg.root, cand)
            pi_dirs = [cand] if _owner.os.path.lexists(cand) else []
        except ValueError as exc:
            rel = _owner._rel_posix(agg.root, cand)
            agg.add_diagnostic(_owner._make_diag(
                _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
                "directory without symlink or reparse point", str(exc)[:200], rel,
                original_locator=_owner._locator(rel, None),
            ))
            pi_dirs = []
    else:
        pi_dirs = _owner._safe_children(pi_root, agg, dirs_only=True, limit=_owner.MAX_PLANNER_RUN_DIRS, sort_by_mtime_desc=True)

    for rdir in pi_dirs:
        rep = rdir / "report.json"
        if not _owner.os.path.lexists(rep):
            continue
        data, sha, rel = _owner._read_strict_json(agg, rep)
        if data is None:
            continue
        rid = str(data.get("run_id") or rdir.name)
        sid = data.get("scope_id") if isinstance(data.get("scope_id"), str) else None
        if not agg.matches_filters(operation_or_run_id=rid, scope_or_flow_id=sid, stage="3B"):
            continue
        newly_added = agg.add_event(
            raw_event=None,
            operation_or_run_id=rid,
            scope_or_flow_id=sid,
            stage="3B",
            attempt=_owner._normalize_attempt(data.get("attempt"), default=1),
            event_type="3b_planning_input",
            status=str(data.get("status") or ("ok" if data.get("ok") else "blocked")),
            executor={"producer": "b-route-planning-input", "runner": None, "consumer": "3b-planner"},
            original_locator=_owner._locator(rel, sha),
            observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
            paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
            termination_reason=data.get("termination_reason") or data.get("reason_code"),
        )
        if newly_added:
            agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=rid)
            agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=rid)
