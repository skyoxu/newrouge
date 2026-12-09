"""Task compilation triplet inventory."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_chapter3_task_scope(
    _owner, root: Path, *, view_deltas: dict[str, list[dict[str, Any]]],
    allocations: dict[str, Any], snapshot: CompilationSnapshot | None,
) -> None:
    cfg_rel = str(_owner.chapter3_task_scope.CONFIG).replace("\\", "/")
    if snapshot is not None:
        snapshot.read(cfg_rel, optional=True)
    try:
        scope = _owner.chapter3_task_scope.load_scope(root)
    except (ValueError, KeyError, TypeError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "valid legacy A chapter3-task-scope.json",
            str(error),
            resume_ref=cfg_rel,
        )
    if scope is None:
        return
    try:
        allowed = _owner.chapter3_task_scope.validate_master(root, scope)
    except (ValueError, KeyError, TypeError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "master task IDs matching frozen chapter3-task-scope.json",
            str(error),
            resume_ref=cfg_rel,
        )
    ops_check: list[dict[str, Any]] = []
    for view in ("back", "gameplay"):
        for delta in view_deltas.get(view, []):
            action = delta["action"]
            if delta.get("task_id") is None:
                ckey = delta["candidate_key"]
                alloc = allocations["task_ids"][ckey]
                ops_check.append({
                    "id": alloc["business_id"],
                    "action": "create",
                    "taskmaster_id": alloc["taskmaster_id"],
                })
            else:
                ops_check.append({
                    "id": delta.get("business_id"),
                    "action": action,
                    "taskmaster_id": delta["task_id"],
                })
    try:
        _owner.chapter3_task_scope.validate_candidate_operations(ops_check, allowed)
    except (ValueError, KeyError, TypeError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "operations compliant with frozen legacy A chapter3-task-scope.json",
            str(error),
            resume_ref=cfg_rel,
        )


def _load_triplet(_owner, snapshot: CompilationSnapshot) -> dict[str, Any]:
    raws = {key: snapshot.read(path) for key, path in _owner.TRIPLET.items()}
    docs = {key: _owner.codec.strict_json_loads(raw) for key, raw in raws.items()}
    join = _owner.records.TaskJoinContext(**docs)
    master_by_id, views = join.indexes()
    # Verify every master task has valid status/subtask shape and at least one view.
    mapped = set(views["back"].values()) | set(views["gameplay"].values())
    unmapped = sorted(set(master_by_id) - mapped)
    _owner._require(
        not unmapped,
        "every master Task mapped by at least one business view",
        unmapped,
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        resume_ref=_owner.TRIPLET["master"],
    )
    for task in master_by_id.values():
        _owner.protection._task_state(task, master=True)
    for view_name in ("back", "gameplay"):
        for row in docs[view_name]:
            _owner.protection._task_state(row, master=False)
    return {
        "raws": raws,
        "docs": docs,
        "join": join,
        "master": master_by_id,
        "views": views,
        "back_by_tid": {row["taskmaster_id"]: row for row in docs["back"]},
        "gameplay_by_tid": {row["taskmaster_id"]: row for row in docs["gameplay"]},
    }
