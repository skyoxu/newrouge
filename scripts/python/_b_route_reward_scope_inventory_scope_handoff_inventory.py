"""Scope handoff inventory."""

from __future__ import annotations

from typing import Any


def _inspect_scope_handoffs_and_task_refs(_owner, m1_full, parsed_json, reward_pilot, target_flow):
    flow_handoffs: list[dict[str, _owner.Any]] = []
    raw_flow_handoffs = target_flow.get("handoffs", [])
    if isinstance(raw_flow_handoffs, list):
        for h in raw_flow_handoffs:
            if isinstance(h, dict):
                flow_handoffs.append(_owner.copy.deepcopy(h))
    if isinstance(m1_full, dict) and isinstance(m1_full.get("handoffs"), list):
        for h in m1_full["handoffs"]:
            if isinstance(h, dict) and (
                h.get("from_flow") == _owner.TARGET_FLOW_ID or h.get("to_flow") == _owner.TARGET_FLOW_ID
            ):
                flow_handoffs.append(_owner.copy.deepcopy(h))

    master_tasks = _owner._extract_master_tasks(parsed_json)
    back_by_tid = _owner._extract_view_by_tid(parsed_json.get(".taskmaster/tasks/tasks_back.json"))
    gp_by_tid = _owner._extract_view_by_tid(parsed_json.get(".taskmaster/tasks/tasks_gameplay.json"))
    master_by_tid = {
        int(t["id"]): t
        for t in master_tasks
        if isinstance(t, dict) and type(t.get("id")) is int
    }

    inspected_task_refs: list[dict[str, _owner.Any]] = []
    for tid in _owner.INSPECTION_REFERENCE_TASK_IDS:
        m = master_by_tid.get(tid)
        b = back_by_tid.get(tid)
        g = gp_by_tid.get(tid)
        inspected_task_refs.append({
            "task_id": tid,
            "present_in_master": m is not None,
            "master_status": m.get("status") if isinstance(m, dict) else None,
            "title": m.get("title") if isinstance(m, dict) else None,
            "back_id": b.get("id") if isinstance(b, dict) else None,
            "gameplay_id": g.get("id") if isinstance(g, dict) else None,
            "role": "inspection_reference_only",
            "is_new_task_allocation": False,
            "mandatory_rebuild_or_rerun_count": None,
        })

    pilot_flow_ids = [
        str(f.get("id"))
        for f in (reward_pilot.get("flows", []) if isinstance(reward_pilot, dict) else [])
        if isinstance(f, dict) and isinstance(f.get("id"), str)
    ]
    return flow_handoffs, inspected_task_refs, pilot_flow_ids
