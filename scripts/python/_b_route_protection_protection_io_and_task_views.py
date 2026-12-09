"""Protection io and task views."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diagnostic(_owner, code: codec.ReasonCode, path: str | None, expected: Any, actual: Any, *, entity_id: str | None, stage: codec.Stage) -> dict:
    return _owner.codec.Diagnostic(code, stage, entity_id,
        {"path": path, "value": expected}, {"path": path, "value": actual}, path).to_dict()


def _fail(_owner, code: codec.ReasonCode, path: str | None, expected: Any, actual: Any, *, entity_id: str | None) -> None:
    value = _owner._diagnostic(code, path, expected, actual, entity_id=entity_id)
    raise _owner.codec.CodecError(_owner.codec.Diagnostic(code, _owner.codec.Stage.BUNDLE,
        value["entity_id"], value["expected"], value["actual"], path))


def _json_bytes(_owner, value: Any) -> bytes:
    _owner.codec.validate_json_value(value)
    return (_owner.json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _same_json(_owner, left: Any, right: Any) -> bool:
    """Use the existing codec, retaining JSON number/boolean distinctions."""
    return _owner.codec.canonical_digest(left) == _owner.codec.canonical_digest(right)


def _read(_owner, root: Path, path: str) -> bytes:
    # Inventory's stricter no-reparse/case checks also apply to logs archives.
    try:
        _owner.inventory.safe_input(root, path, allow_logs=True)
        return _owner.codec.read_reference_bytes(root, path)
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError) as error:
        code = _owner.codec.ReasonCode.READ_ERROR if isinstance(error, OSError) else _owner.codec.ReasonCode.UNSAFE_PATH
        _owner._fail(code, path, "readable canonical contained regular file", type(error).__name__)


def _checked_digest(_owner, value: Any, path: str | None) -> str:
    if type(value) is not str or _owner.re.fullmatch(r"sha256:[0-9a-f]{64}", value) is None:
        _owner._fail(_owner.codec.ReasonCode.INVALID_DIGEST, path, "sha256:<64 lowercase hex digits>", value)
    return value


def _task_shape(_owner, task: Any) -> None:
    _owner.codec.validate_json_value(task)
    if type(task) is not dict:
        _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, None, "Task object", type(task).__name__)
    if "subtasks" in task and (type(task["subtasks"]) is not list
            or any(type(row) is not dict for row in task["subtasks"])):
        _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, None, "direct subtasks array of objects", "invalid subtasks")


def task_definition_projection(_owner, task: Any) -> dict:
    """Copy a Task, excluding only its status and direct subtasks[].status."""
    _owner._task_shape(task)
    result = _owner.copy.deepcopy(task)
    result.pop("status", None)
    for subtask in result.get("subtasks", []):
        subtask.pop("status", None)
    return result


def _task_state(_owner, task: dict, *, master: bool) -> dict:
    _owner._task_shape(task)
    allowed = _owner.inventory.MASTER_STATES if master else _owner.inventory.VIEW_STATES
    if type(task.get("status")) is not str or task["status"] not in allowed:
        _owner._fail(_owner.codec.ReasonCode.INVALID_ENUM, None, "original valid Task status", task.get("status"))
    result = {"status": task["status"], "subtasks": []}
    for index, subtask in enumerate(task.get("subtasks", [])):
        # A missing direct subtask status is retained as missing, never defaulted.
        if "status" in subtask and (type(subtask["status"]) is not str
                                   or subtask["status"] not in _owner.inventory.VIEW_STATES):
            _owner._fail(_owner.codec.ReasonCode.INVALID_ENUM, None, "original valid subtask status", subtask["status"])
        result["subtasks"].append({"index": index, "id": subtask.get("id"),
            "status_present": "status" in subtask, "status": subtask.get("status")})
    return result


def _join(_owner, documents: Any) -> tuple[dict, dict]:
    if type(documents) is not dict or set(documents) != set(_owner.inventory.TRIPLET):
        _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, None, "complete master/back/gameplay documents", "invalid triplet")
    tasks, views = _owner.TaskJoinContext(**documents).indexes()
    mapped = set(views["back"].values()) | set(views["gameplay"].values())
    missing = sorted(set(tasks) - mapped)
    if missing:
        _owner._fail(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.inventory.TRIPLET["master"],
              "every master Task mapped by at least one business view", missing)
    return tasks, views


def triplet_definition_projection(_owner, documents: Any) -> dict:
    """Project only real Task rows, preserving envelopes, unknowns and order."""
    _owner._join(documents)
    result = _owner.copy.deepcopy(documents)
    result["master"]["master"]["tasks"] = [_owner.task_definition_projection(row)
        for row in documents["master"]["master"]["tasks"]]
    for name in ("back", "gameplay"):
        result[name] = [_owner.task_definition_projection(row) for row in documents[name]]
    return result
