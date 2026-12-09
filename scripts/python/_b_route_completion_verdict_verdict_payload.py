"""Completion verdict verdict payload."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _base_verdict_payload(_owner, *, level: str, operation: str, started: float) -> dict[str, Any]:
    return {
        "schema_version": _owner.SCHEMA,
        "ok": False,
        "level": level,
        "verdict_status": "blocked",
        "verified_scope": "none",
        "operation": operation,
        "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        "reason": "",
        "task_id": None,
        "flow_id": None,
        "scope_id": None,
        "input_set_digest": None,
        "snapshot_digest": None,
        "source_revision": None,
        "workspace_dirty": None,
        "task_local_satisfied": False,
        "automated_flow_passed": False,
        "flow_completed": False,
        "flow_status": "unknown",
        "automated_milestone_passed": False,
        "cumulative_full_mvg_completed": False,
        "milestone_completed": False,
        "non_flow_completed": False,
        "runtime_verified": False,
        "protocol_fixture_satisfied_only": False,
        "manual_pending": False,
        "cross_snapshot_splicing_detected": False,
        "forced_premature_future_implementation": False,
        "dedicated_integration_owner_task_ids": [],
        "blocking_participant_task_ids": [],
        "missing_flow_obligations": {
            "missing_tasks": [],
            "missing_tests": [],
            "missing_implementations": [],
            "missing_chapter7_slices": [],
            "pending_manual_obligations": [],
        },
        "evidence_tier_violations": [],
        "failed_existing_flows": [],
        "failed_tests": [],
        "skipped_tests": [],
        "out_of_scope_future_tracked": [],
        "flow_verdicts": {},
        "manual_signoff_verified": [],
        "chapter7_slice": None,
        "receipt_paths": [],
        "manifest_path": None,
        "verification_scope_path": None,
        "diagnostics": [],
        "report_path": None,
        "events_log_path": None,
        "metrics": {"active_elapsed_seconds": _owner._elapsed(started)},
        "INVARIANT_FLAGS": dict(_owner.INVARIANT_FLAGS),
        **_owner.INVARIANT_FLAGS,
    }


def _finalize_verdict(
    _owner, root: Path | None, payload: dict[str, Any], report_target: tuple[Path, str] | None,
    events_target: tuple[Path, str] | None, started: float,
) -> dict[str, Any]:
    payload["metrics"] = {"active_elapsed_seconds": _owner._elapsed(started)}
    for key, val in _owner.INVARIANT_FLAGS.items():
        payload[key] = val
    payload["INVARIANT_FLAGS"] = dict(_owner.INVARIANT_FLAGS)

    # Write --report BEFORE --events-log so a failing exclusive report write never pollutes events.
    if report_target is not None and root is not None:
        rep_path, rep_rel = report_target
        if events_target is not None:
            payload["events_log_path"] = events_target[1]
        _owner._write_exclusive_report(root, rep_path, rep_rel, payload)

    if events_target is not None:
        ev_path, ev_rel = events_target
        _owner.evidence_reuse.append_deduplicated_event(ev_path, {
            "event_type": "completion_verdict_evaluated",
            "level": payload.get("level"),
            "ok": payload.get("ok"),
            "verdict_status": payload.get("verdict_status"),
            "verified_scope": payload.get("verified_scope"),
            "reason_code": payload.get("reason_code"),
            "reason": payload.get("reason"),
            "task_id": payload.get("task_id"),
            "flow_id": payload.get("flow_id"),
            "scope_id": payload.get("scope_id"),
            "snapshot_digest": payload.get("snapshot_digest"),
            "task_local_satisfied": payload.get("task_local_satisfied"),
            "flow_completed": payload.get("flow_completed"),
            "cumulative_full_mvg_completed": payload.get("cumulative_full_mvg_completed"),
            "milestone_completed": payload.get("milestone_completed"),
            "non_flow_completed": payload.get("non_flow_completed"),
            "runtime_verified": payload.get("runtime_verified"),
        })
        payload["events_log_path"] = ev_rel

    return payload
