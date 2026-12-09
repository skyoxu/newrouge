"""Knowledge projection graph primitives."""

from __future__ import annotations

from typing import Any


def _node(_owner, kind: str, node_id: str, **extra: Any) -> dict[str, Any]:
    node = {
        "kind": kind, "id": node_id,
        "planning_state": "legacy_unmapped",
        "implementation_state": "no_task_yet",
        "runtime_state": "unverified",
        "evidence_level": "unverified",
        "evidence_levels": [],
        "original_locator": None,
        "diagnostics": [],
    }
    node.update(extra)
    return node


def _rows(_owner, document: Any, key: str) -> list[dict[str, Any]]:
    if isinstance(document, dict) and isinstance(document.get(key), list):
        return [row for row in document[key] if isinstance(row, dict)]
    return []


def _task_rows(_owner, document: Any) -> list[dict[str, Any]]:
    if isinstance(document, dict):
        master = document.get("master")
        if isinstance(master, dict) and isinstance(master.get("tasks"), list):
            return [row for row in master["tasks"] if isinstance(row, dict)]
        if isinstance(document.get("tasks"), list):
            return [row for row in document["tasks"] if isinstance(row, dict)]
    if isinstance(document, list):
        return [row for row in document if isinstance(row, dict)]
    return []


def _walk_strings(_owner, value: Any, sink: list[str], depth: int) -> None:
    if depth > 12:
        return
    if type(value) is str:
        sink.append(value)
    elif isinstance(value, dict):
        for child in value.values():
            _owner._walk_strings(child, sink, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _owner._walk_strings(child, sink, depth + 1)


def _resource_refs(_owner, value: Any) -> tuple[set[str], set[str]]:
    strings: list[str] = []
    _owner._walk_strings(value, strings)
    contracts: set[str] = set()
    scenes: set[str] = set()
    for text in strings:
        contracts.update(match.group(0) for match in _owner._CONTRACT_RE.finditer(text))
        scenes.update(match.group(1) for match in _owner._SCENE_RE.finditer(text))
    return contracts, scenes


def _aggregate_implementation(_owner, states: list[str]) -> str:
    if not states:
        return "no_task_yet"
    if all(state == "done_in_taskmaster" for state in states):
        return "done_in_taskmaster"
    if any(state in ("in_progress", "done_in_taskmaster") for state in states):
        return "in_progress"
    return "pending"


def _binding_planning_state(_owner, stages: set[str]) -> str | None:
    if "5" in stages:
        return "stage5_bound"
    if "4" in stages:
        return "stage4_bound"
    if "3C" in stages:
        return "3c_compiled"
    return None


def _logical_four_part(_owner, flow: dict[str, Any]) -> dict[str, Any]:
    return {
        "state_change": {"entry_condition": flow.get("entry_condition"), "success_end": flow.get("success_end"),
                         "state_owners": _owner._as_list(flow.get("state_owners"))},
        "action_or_handoff": {"entry": flow.get("entry"), "handoffs": _owner._as_list(flow.get("handoffs"))},
        "user_visible_feedback": {"observable_result": flow.get("observable_result") or flow.get("outcome")},
        "verification_entry": {"verification_targets": _owner._as_list(flow.get("verification_targets"))
                               or _owner._as_list(flow.get("test_ids"))},
    }


def _origin_tasks(_owner, chain: dict[str, Any]) -> set[str]:
    tasks: set[str] = set()
    origins = chain.get("origins") if isinstance(chain.get("origins"), dict) else None
    for key in ("tasks", "entries", "origins"):
        for row in _owner._rows(origins, key):
            if _owner._id(row.get("task_id")) is not None:
                tasks.add(_owner._id(row.get("task_id")))
    for row in chain.get("task_index") or []:
        if _owner._id(row.get("task_id")) is not None:
            tasks.add(_owner._id(row.get("task_id")))
    return tasks
