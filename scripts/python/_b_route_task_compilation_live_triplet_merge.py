"""Task compilation live triplet merge."""

from __future__ import annotations

from typing import Any


def _merge_subtask_statuses(_owner, target_subtasks: list[dict[str, Any]], live_subtasks: list[dict[str, Any]]) -> None:
    live_by_id = {
        sub["id"]: sub for sub in live_subtasks if isinstance(sub, dict) and sub.get("id") is not None
    }
    for index, sub in enumerate(target_subtasks):
        if not isinstance(sub, dict):
            continue
        live_sub = None
        if sub.get("id") is not None:
            live_sub = live_by_id.get(sub["id"])
        elif index < len(live_subtasks) and isinstance(live_subtasks[index], dict):
            live_sub = live_subtasks[index]
        if live_sub is None:
            continue
        if "status" in live_sub:
            _owner._require(
                type(live_sub["status"]) is str and live_sub["status"] in _owner.inventory.VIEW_STATES,
                "valid live subtask status",
                live_sub["status"],
                _owner.codec.ReasonCode.INVALID_ENUM,
            )
            sub["status"] = live_sub["status"]
        else:
            sub.pop("status", None)


def merge_live_triplet_payload(_owner, path: str, live_before_raw: bytes, frozen_after_payload: Any) -> Any:
    """Merge live Task and direct subtask status into a compiled triplet payload without changing definitions."""
    live = _owner.codec.strict_json_loads(live_before_raw)
    merged = _owner.deepcopy(frozen_after_payload)
    norm = path.casefold()
    if norm == ".taskmaster/tasks/tasks.json":
        _owner._require(
            type(live) is dict and type(live.get("master")) is dict and type(live["master"].get("tasks")) is list,
            "valid live master tasks container",
            path,
            _owner.codec.ReasonCode.INVALID_TYPE,
        )
        live_by_id = {row["id"]: row for row in live["master"]["tasks"]}
        for row in merged["master"]["tasks"]:
            live_row = live_by_id.get(row["id"])
            if live_row is None:
                continue
            status = live_row.get("status")
            _owner._require(
                type(status) is str and status in _owner.inventory.MASTER_STATES,
                "valid live master Task status",
                status,
                _owner.codec.ReasonCode.INVALID_ENUM,
            )
            row["status"] = status
            if "subtasks" in row and "subtasks" in live_row:
                _owner._merge_subtask_statuses(row["subtasks"], live_row["subtasks"])
    elif norm in (".taskmaster/tasks/tasks_back.json", ".taskmaster/tasks/tasks_gameplay.json"):
        _owner._require(type(live) is list, "valid live business-view task list", path, _owner.codec.ReasonCode.INVALID_TYPE)
        live_by_key = {(row["id"], row["taskmaster_id"]): row for row in live}
        for row in merged:
            live_row = live_by_key.get((row["id"], row["taskmaster_id"]))
            if live_row is None:
                continue
            status = live_row.get("status")
            _owner._require(
                "status" in live_row and type(status) is str and status in _owner.inventory.VIEW_STATES,
                "valid live business-view Task status",
                status,
                _owner.codec.ReasonCode.INVALID_ENUM,
            )
            row["status"] = status
            if "subtasks" in row and "subtasks" in live_row:
                _owner._merge_subtask_statuses(row["subtasks"], live_row["subtasks"])
    else:
        _owner._fail(_owner.codec.ReasonCode.INVALID_REFERENCE, "actual Task triplet path", path)
    return merged


def merge_live_triplet_bytes(_owner, path: str, live_before_raw: bytes, frozen_after_payload: Any) -> bytes:
    """Deterministically serialize merged triplet bytes and prove exact projection invariance."""
    merged = _owner.merge_live_triplet_payload(path, live_before_raw, frozen_after_payload)
    out_raw = _owner.projection.serialized(merged)
    expected_proj = _owner.records.task_document_digest(path, _owner.projection.serialized(frozen_after_payload))
    actual_proj = _owner.records.task_document_digest(path, out_raw)
    _owner._require(
        actual_proj == expected_proj,
        expected_proj,
        actual_proj,
        _owner.codec.ReasonCode.DIGEST_MISMATCH,
        resume_ref=path,
    )
    return out_raw
