"""Observability operation scan."""

from __future__ import annotations

from pathlib import Path


def _scan_operation_store(_owner, agg, ci_root):
    ops_root = ci_root / "b-route-operations"
    for f in _owner._safe_children(ops_root, agg, files_only=True, limit=_owner.MAX_OPERATION_DIRS):
        if f.name.endswith(".json"):
            _owner._ingest_apply_journal(agg, f)
    ops_sub = ops_root / "operations"
    if agg.filter_operation_id:
        op_hash = _owner.hashlib.sha256(agg.filter_operation_id.encode("utf-8")).hexdigest()
        cand_dirs = [ops_sub / op_hash]
        if _owner._is_safe_fs_segment(agg.filter_operation_id):
            cand_dirs.append(ops_sub / agg.filter_operation_id)
        op_dirs: list[Path] = []
        for d in cand_dirs:
            try:
                _owner._check_ancestors_no_reparse(agg.root, d)
                if _owner.os.path.lexists(d):
                    op_dirs.append(d)
            except ValueError as exc:
                rel = _owner._rel_posix(agg.root, d)
                agg.add_diagnostic(_owner._make_diag(
                    _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
                    "directory without symlink or reparse point", str(exc)[:200], rel,
                    original_locator=_owner._locator(rel, None),
                ))
    else:
        op_dirs = _owner._safe_children(ops_sub, agg, dirs_only=True, limit=_owner.MAX_OPERATION_DIRS)
    for odir in op_dirs:
        for f in _owner._safe_children(odir, agg, files_only=True, limit=50):
            if f.name.endswith(".json"):
                _owner._ingest_apply_journal(agg, f, default_op_id=odir.name)


def _scan_task_compilation_logs(_owner, agg, ci_root):
    tc_roots: list[Path] = [ci_root / "b-route-task-compilation"]
    for date_dir in _owner._safe_children(ci_root, agg, dirs_only=True, limit=_owner.MAX_LOG_DATES):
        if _owner._DATE_DIR_RE.fullmatch(date_dir.name):
            tc_roots.append(date_dir / "b-route-task-compilation")
    for tc_base in tc_roots:
        for item in _owner._safe_children(tc_base, agg, limit=_owner.MAX_OPERATION_DIRS):
            if item.is_file() and item.name.endswith(".jsonl"):
                _owner._ingest_events_jsonl(agg, item, default_stage="3C")
            elif item.is_dir():
                for child in _owner._safe_children(item, agg, files_only=True, limit=50):
                    if child.name.endswith(".jsonl"):
                        _owner._ingest_events_jsonl(agg, child, default_stage="3C", default_run_id=item.name)
                    elif child.name.endswith(".json"):
                        _owner._ingest_apply_journal(agg, child, default_op_id=item.name)


def _scan_bounded_stage_logs(_owner, agg, ci_root):
    stage_dirs = (
        ("b-route-task-preview", "3C"),
        ("b-route-chapter4-binding", "4"),
        ("b-route-stage5-obligations", "5"),
        ("b-route-chapter5-readiness", "5"),
        ("b-route-defect-routing", "rework"),
        ("b-route-reopen", "rework"),
        ("b-route-chapter7-slice", "7"),
    )
    for folder, stage_label in stage_dirs:
        base = ci_root / folder
        for item in _owner._safe_children(base, agg, limit=_owner.MAX_OPERATION_DIRS):
            files_to_read: list[Path] = []
            if item.is_file() and item.name.endswith(".json"):
                files_to_read.append(item)
            elif item.is_dir():
                for child in _owner._safe_children(item, agg, files_only=True, limit=50):
                    if child.name.endswith(".json"):
                        files_to_read.append(child)
                    elif child.name.endswith(".jsonl"):
                        _owner._ingest_events_jsonl(agg, child, default_stage=stage_label, default_run_id=item.name)
            for fpath in files_to_read:
                data, sha, rel = _owner._read_strict_json(agg, fpath)
                if data is None:
                    continue
                op_or_run = str(data.get("operation_id") or data.get("run_id") or fpath.parent.name)
                scope_or_flow = data.get("flow_id") or data.get("scope_id")
                scope_str = str(scope_or_flow) if scope_or_flow is not None else None
                if not agg.matches_filters(
                    operation_or_run_id=op_or_run,
                    scope_or_flow_id=scope_str,
                    stage=stage_label,
                    task_id=data.get("task_id"),
                ):
                    continue
                newly_added = agg.add_event(
                    raw_event=data if data.get("event_id") else None,
                    operation_or_run_id=op_or_run,
                    scope_or_flow_id=scope_str,
                    stage=stage_label,
                    attempt=_owner._normalize_attempt(data.get("attempt"), default=1),
                    event_type=str(data.get("event_type") or data.get("defect_class") or folder),
                    status=str(data.get("status") or ("ok" if data.get("ok") else "blocked")),
                    executor={"producer": folder, "runner": data.get("runner"), "consumer": data.get("return_stage") or "downstream"},
                    original_locator=_owner._locator(rel, sha),
                    observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
                    paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
                    return_stage=data.get("return_stage") if isinstance(data.get("return_stage"), str) else None,
                    termination_reason=data.get("termination_reason") or data.get("reason") or data.get("reason_code"),
                    task_id=data.get("task_id"),
                    reason_code=data.get("reason_code") if isinstance(data.get("reason_code"), str) else None,
                    defect_class=data.get("defect_class") if isinstance(data.get("defect_class"), str) else None,
                )
                if newly_added:
                    agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=op_or_run)
                    agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=scope_or_flow or op_or_run)
                    agg.record_model_estimates(data)


def _scan_governed_operations(_owner, agg: _Aggregator) -> None:
    ci_root = agg.root / "logs" / "ci"

    _scan_operation_store(_owner, agg, ci_root)
    _scan_task_compilation_logs(_owner, agg, ci_root)
    _scan_bounded_stage_logs(_owner, agg, ci_root)
