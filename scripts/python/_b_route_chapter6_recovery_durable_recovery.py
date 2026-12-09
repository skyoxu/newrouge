"""Chapter6 recovery durable recovery."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter6_recovery_durable_stop_loss_signals as _durable_stop_loss_signals


def _collect_durable_recovery_records(_owner, root_path, tid_str, ci_root):
    run_records: list[dict[str, Any]] = []
    if tid_str and ci_root.is_dir():
        patterns = (
            f"*/sc-review-pipeline-task-{tid_str}-*",
            f"*/sc-review-pipeline-task-{tid_str}",
            f"*/sc-needs-fix-fast-task-{tid_str}-*",
            f"*/sc-needs-fix-fast-task-{tid_str}",
        )
        seen_dirs: set[Path] = set()
        for pat in patterns:
            for cand in ci_root.glob(pat):
                if not cand.is_dir():
                    continue
                resolved = cand.resolve()
                if resolved in seen_dirs:
                    continue
                seen_dirs.add(resolved)
                summary_path = resolved / "summary.json"
                marathon_path = resolved / "marathon-state.json"
                ctx_path = resolved / "execution-context.json"
                events_path = resolved / "run-events.jsonl"
                frozen_path = resolved / _owner.RECOVERY_INPUT_SET_FILENAME
                if not any(p.is_file() for p in (summary_path, marathon_path, ctx_path, events_path, frozen_path)):
                    continue
                summary = _owner._safe_read_json(summary_path) or {}
                marathon = _owner._safe_read_json(marathon_path) or {}
                ctx = _owner._safe_read_json(ctx_path) or {}
                frozen = _owner._safe_read_json(frozen_path) or {}
                mtime_ns = max(
                    (p.stat().st_mtime_ns for p in (summary_path, marathon_path, ctx_path, events_path, frozen_path) if p.is_file()),
                    default=0,
                )
                date_folder = resolved.parent.name
                run_id = str(
                    summary.get("run_id")
                    or marathon.get("run_id")
                    or ctx.get("run_id")
                    or ""
                ).strip()
                status = str(summary.get("status") or marathon.get("status") or ctx.get("status") or "").strip().lower()
                reason = str(summary.get("reason") or marathon.get("stop_reason") or "").strip()
                diagnostics: dict[str, Any] = {}
                for src in (ctx, marathon, summary):
                    d = src.get("diagnostics")
                    if isinstance(d, dict):
                        diagnostics.update(d)
                run_records.append(
                    {
                        "dir": resolved,
                        "rel_dir": _owner._repo_rel(root_path, resolved),
                        "date_folder": date_folder,
                        "mtime_ns": mtime_ns,
                        "run_id": run_id,
                        "cmd": str(summary.get("cmd") or ctx.get("cmd") or "").strip(),
                        "status": status,
                        "reason": reason,
                        "failed_step": str(summary.get("failed_step") or ctx.get("failed_step") or "").strip(),
                        "diagnostics": diagnostics,
                        "marathon": marathon,
                        "execution_context": ctx,
                        "summary": summary,
                        "frozen_baseline": frozen if frozen.get("schema_version") == _owner.RECOVERY_INPUT_SET_SCHEMA else None,
                    }
                )

    run_records.sort(key=lambda r: (r["date_folder"], r["mtime_ns"], r["rel_dir"]))
    return run_records


def scan_durable_recovery_signals(
    _owner, root: Path | str, task_id: Any, *, current_run_dir: Path | str | None,
) -> dict[str, Any]:
    """Scan all durable task run directories across all date folders; immune to deleted markers or rebuilt Knowledge."""
    root_path = Path(root).resolve()
    tid_str = str(task_id or "").strip()
    current_resolved = Path(current_run_dir).resolve() if current_run_dir is not None else None
    ci_root = root_path / "logs" / "ci"

    run_records = _collect_durable_recovery_records(_owner, root_path, tid_str, ci_root)

    prior_records = [r for r in run_records if current_resolved is None or r["dir"] != current_resolved]
    (
        active_signals, failed_runs, consecutive_failures, total_step_retries, total_resume_count,
        failure_families, latest_stopped_record, latest_frozen_recovery_epoch,
    ) = _durable_stop_loss_signals._summarize_durable_recovery_runs(_owner, prior_records)
    same_family_streak, source_changed, blocking_signal, blocking_reason, blocking_run_rel = (
        _durable_stop_loss_signals._evaluate_active_durable_recovery_signals(_owner,
            root_path, prior_records, active_signals, failure_families, latest_stopped_record,
        )
    )

    latest_any = run_records[-1] if run_records else None
    latest_prior = prior_records[-1] if prior_records else None
    return {
        "task_id": tid_str,
        "durable_run_count": len(run_records),
        "prior_run_count": len(prior_records),
        "durable_run_dirs": [r["rel_dir"] for r in run_records],
        "latest_durable_run_dir": latest_any["rel_dir"] if latest_any else "",
        "latest_durable_run_id": latest_any["run_id"] if latest_any else "",
        "latest_prior_run_dir": latest_prior["rel_dir"] if latest_prior else "",
        "latest_frozen_recovery_epoch": latest_frozen_recovery_epoch,
        "failed_runs": failed_runs,
        "consecutive_failures": consecutive_failures,
        "same_family_streak": same_family_streak,
        "total_step_retries": total_step_retries,
        "total_resume_count": total_resume_count,
        "active_stop_loss_signals": active_signals,
        "source_changed_since_last_stop": source_changed,
        "blocked_by": blocking_signal,
        "blocking_reason": blocking_reason,
        "blocking_run_dir": blocking_run_rel,
        "has_active_stop_loss": bool(blocking_signal),
    }
