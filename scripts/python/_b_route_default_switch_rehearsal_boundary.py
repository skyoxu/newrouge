"""Rehearsal boundary."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _active_rehearsal_workspace(_owner, root: Path):
    resolved = _owner.Path(root).resolve()
    _owner._ACTIVE_REHEARSAL_ROOTS.add(resolved)
    try:
        yield resolved
    finally:
        _owner._ACTIVE_REHEARSAL_ROOTS.discard(resolved)


def _relation_for(_owner, operation: dict[str, Any]) -> dict[str, Any]:
    return {
        "operation_id": operation["operation_id"],
        "frozen_digest": operation["frozen_digest"],
        "request_raw_digest": operation["request_raw_digest"],
        "effects_digest": _owner.codec.canonical_digest(operation["frozen"]["targets"]),
    }


def _relation_for_committed(_owner, root: Path, operation_id: str) -> dict[str, Any]:
    """Build exact compensation relation from local operation.json or clean-clone commits/{op_id}.json."""
    root_path = _owner.Path(root).resolve()
    op_rel = _owner.journal._operation_ref(operation_id)
    if (root_path / op_rel).is_file():
        return _owner._relation_for(_owner.journal.read_operation(root_path, operation_id=operation_id))
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    commit_raw, commit_doc = _owner._read_json(root_path, commit_rel)
    assert commit_raw is not None and isinstance(commit_doc, dict)
    return {
        "operation_id": operation_id,
        "frozen_digest": commit_doc["operation_digest"],
        "request_raw_digest": _owner.codec.raw_digest(commit_raw),
        "effects_digest": _owner.codec.canonical_digest(commit_doc["targets"]),
    }
