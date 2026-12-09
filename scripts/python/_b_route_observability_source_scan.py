"""Observability source scan."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _scan_3a_sources(_owner, agg: _Aggregator) -> None:
    ci_root = agg.root / "logs" / "ci"
    candidates: list[Path] = []

    # Direct logs/ci/b-route-source-audit/<run>/<attempt>/report.json
    direct_audit = ci_root / "b-route-source-audit"
    for run_dir in _owner._safe_children(direct_audit, agg, dirs_only=True, limit=_owner.MAX_PLANNER_RUN_DIRS):
        if agg.filter_run_id and run_dir.name != agg.filter_run_id:
            continue
        if _owner.os.path.lexists(run_dir / "report.json"):
            candidates.append(run_dir / "report.json")
        for att_dir in _owner._safe_children(run_dir, agg, dirs_only=True, limit=50):
            if _owner.os.path.lexists(att_dir / "report.json"):
                candidates.append(att_dir / "report.json")

    # Date folders logs/ci/<YYYY-MM-DD>/b-route-sources|b-route-source-audit
    for date_dir in _owner._safe_children(ci_root, agg, dirs_only=True, limit=_owner.MAX_LOG_DATES):
        if not _owner._DATE_DIR_RE.fullmatch(date_dir.name):
            continue
        for sub_name in ("b-route-sources", "b-route-source-audit"):
            base = date_dir / sub_name
            for run_dir in _owner._safe_children(base, agg, dirs_only=True, limit=_owner.MAX_PLANNER_RUN_DIRS):
                if agg.filter_run_id and run_dir.name != agg.filter_run_id:
                    continue
                if _owner.os.path.lexists(run_dir / "report.json"):
                    candidates.append(run_dir / "report.json")
                for child in _owner._safe_children(run_dir, agg, dirs_only=True, limit=50):
                    if _owner.os.path.lexists(child / "report.json"):
                        candidates.append(child / "report.json")
                    for leaf in _owner._safe_children(child, agg, dirs_only=True, limit=20):
                        if _owner.os.path.lexists(leaf / "report.json"):
                            candidates.append(leaf / "report.json")

    for report_path in candidates:
        data, sha, rel = _owner._read_strict_json(agg, report_path)
        if data is None:
            continue
        run_id = str(data.get("run_id") or report_path.parent.parent.name)
        scope_id = data.get("scope_id") if isinstance(data.get("scope_id"), str) else None
        attempt = _owner._normalize_attempt(
            data.get("attempt_id") if data.get("attempt_id") is not None else data.get("attempt"),
            default=report_path.parent.name,
        )
        disp = _owner._first_nonneg_int(
            data.get("runner_dispatch_count"),
            data.get("actual_dispatches"),
            data.get("dispatches_used"),
        ) or 0
        if not agg.matches_filters(operation_or_run_id=run_id, scope_or_flow_id=scope_id, stage="3A"):
            continue
        newly_added = agg.add_event(
            raw_event=None,
            operation_or_run_id=run_id,
            scope_or_flow_id=scope_id,
            stage="3A",
            attempt=attempt,
            event_type=str(data.get("stage") or "3a_source_audit"),
            status=str(data.get("status") or ("ok" if data.get("ok") or data.get("planning_eligible") else "blocked")),
            executor={
                "producer": "b-route-sources",
                "runner": data.get("runner") or data.get("model"),
                "consumer": "3b-planning-gate",
            },
            original_locator=_owner._locator(rel, sha),
            observed_active_elapsed_seconds=_owner._active_elapsed_from_payload(data),
            paused_or_wall_clock_seconds=_owner._wall_clock_from_payload(data),
            actual_dispatch_count=disp,
            return_stage=data.get("return_stage") if isinstance(data.get("return_stage"), str) else None,
            termination_reason=data.get("termination_reason") or data.get("reason") or data.get("reason_code"),
        )
        if not newly_added:
            continue
        agg.ingest_payload_diagnostics(data, rel=rel, sha=sha, entity=run_id)
        agg.inspect_quality_floor(data, rel=rel, sha=sha, entity=scope_id or run_id)
        agg.record_model_estimates(data)
        if disp > 0:
            agg.observed_actual_dispatches += disp


def _is_receipt_dispatched(_owner, rdata: dict[str, Any]) -> bool:
    """Return True only when a dispatch receipt reflects an actual execution (not status=='reserved' without outcome)."""
    r_status = str(rdata.get("status") or "").strip().lower()
    outcome = rdata.get("outcome")
    if r_status == "reserved":
        return isinstance(outcome, dict) and bool(outcome) and str(outcome.get("status") or "").strip().lower() != "reserved"
    return bool(r_status) or (isinstance(outcome, dict) and bool(outcome))
