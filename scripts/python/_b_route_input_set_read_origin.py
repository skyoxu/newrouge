"""Input set read origin."""

from __future__ import annotations

from typing import Any


def _write_input_origin_summary(_owner, root_path, task_id, operation, result):
    origin = _owner._resolve_input_task_origin(
        root_path,
        task_id,
        operation=operation,
    )
    result["origin_summary"] = {
        "route": origin["route"],
        "governance_state": origin["governance_state"],
        "applicable_set_digest": origin["applicable_set_digest"],
        "applicable_scope_ids": list(origin["applicable_scope_ids"]),
        "non_flow_summary": _owner.deepcopy(origin["non_flow_summary"]),
        "pending_summary": _owner.deepcopy(origin["pending_summary"]),
    }
    result["route"] = origin["route"]
    result["governance_state"] = origin["governance_state"]
    result["applicable_set_digest"] = origin["applicable_set_digest"]

    if not origin["ok"] or not origin["stable"] or origin["route"] == "blocked":
        diags = list(origin["diagnostics"])
        is_drift = (not origin["stable"]) or any(
            d.get("reason_code") == _owner.codec.ReasonCode.FILE_CHANGED.value for d in diags
        )
        result["diagnostics"] = diags
        result["stable"] = bool(origin["stable"]) and not is_drift
        inferred_stages = [_owner._stage_for_diag(d) for d in diags]
        result["return_stage"] = _owner._earliest_stage(inferred_stages)
        return None, (result, is_drift)
    return origin, None


def _read_input_pending_graph(_owner, root_path, observations, task_id):
    pending_summary_local: dict[str, Any] = {
        "legacy_pending_clear": False,
        "blocking_operations": [],
        "non_overlapping_unapplied_operations": [],
    }
    graph_bytes_holder: dict[str, Any] = {"bytes": None}
    _graph, unapplied_ops = _owner.resolver._inspect_pending(
        root_path,
        observations,
        task_id,
        pending_summary=pending_summary_local,
        graph_bytes_holder=graph_bytes_holder,
    )
    initial_graph_bytes = graph_bytes_holder["bytes"]
    return unapplied_ops, initial_graph_bytes
