"""Scope runner stop loss."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_durable_stop_loss(_owner, root: Path, task_ids: list[int]) -> dict[str, Any]:
    """Check durable cross-date stop-loss signals for all in-scope tasks."""
    triggered_tasks: list[int] = []
    signals: list[dict[str, Any]] = []
    for tid in sorted(set(task_ids)):
        scan = _owner.ch6_recovery.scan_durable_recovery_signals(root, tid)
        if scan.get("has_active_stop_loss"):
            triggered_tasks.append(tid)
            signals.append({
                "task_id": tid,
                "blocked_by": scan.get("blocked_by", ""),
                "blocking_reason": scan.get("blocking_reason", ""),
                "blocking_run_dir": scan.get("blocking_run_dir", ""),
                "active_stop_loss_signals": list(scan.get("active_stop_loss_signals") or []),
            })
    return {
        "triggered": bool(triggered_tasks),
        "source": "durable_task_signal" if triggered_tasks else None,
        "signals": signals,
        "task_ids": triggered_tasks,
        "failed_prerequisite_id": None,
        "skipped_test_ids": [],
    }
