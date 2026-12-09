"""Observability report axes."""

from __future__ import annotations

from typing import Any


def _index_observability_axes(_owner, agg):
    by_op_or_run: dict[str, list[str]] = {}
    by_scope_or_flow: dict[str, list[str]] = {}
    by_stage: dict[str, list[str]] = {}
    by_attempt: dict[str, list[str]] = {}
    by_event_id: dict[str, dict[str, Any]] = {}

    for ev in agg.events:
        eid = ev["event_id"]
        op_key = str(ev["operation_or_run_id"] or "unscoped")
        sf_key = str(ev["scope_or_flow_id"] or "unscoped")
        st_key = str(ev["stage"] or "unknown")
        at_key = str(ev["attempt"])
        by_op_or_run.setdefault(op_key, []).append(eid)
        by_scope_or_flow.setdefault(sf_key, []).append(eid)
        by_stage.setdefault(st_key, []).append(eid)
        by_attempt.setdefault(at_key, []).append(eid)
        by_event_id[eid] = {
            "operation_or_run_id": ev["operation_or_run_id"],
            "scope_or_flow_id": ev["scope_or_flow_id"],
            "stage": ev["stage"],
            "attempt": ev["attempt"],
            "event_type": ev["event_type"],
            "status": ev["status"],
            "original_locator": ev["original_locator"],
        }
    return     {
        "by_operation_or_run_id": by_op_or_run,
        "by_scope_or_flow_id": by_scope_or_flow,
        "by_stage": by_stage,
        "by_attempt": by_attempt,
        "by_event_id": by_event_id,
    }
