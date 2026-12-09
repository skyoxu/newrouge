"""Stage5 obligations binding operations."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _result(
    _owner, envelope: dict[str, Any], *, semantics: dict[str, Any] | None, event_log: str | None,
) -> dict[str, Any]:
    meta = envelope["frozen"]["binding_meta"]
    res = {
        "producer": _owner.PRODUCER,
        "operation_id": envelope["operation_id"],
        "state": envelope["state"],
        "scope_ids": envelope["frozen"]["scope_ids"],
        "request_digest": envelope["request_digest"],
        "frozen_digest": envelope["frozen_digest"],
        "allocations": envelope["frozen"]["allocations"],
        "has_public_changes": meta["has_public_changes"],
        "public_sync_paths": [e["path"] for e in meta["public_sync_entries"]],
        "task_input_set_digests": _owner.deepcopy(meta["task_input_set_digests"]),
        "resume_ref": _owner.journal._operation_ref(envelope["operation_id"]),
        "formal_adoption": False,
        "diagnostics": [],
        **_owner.FLAGS,
    }
    if semantics is not None:
        res["stage5_semantics"] = semantics
    if event_log is not None:
        res["event_log"] = event_log
    return res


def preview(_owner, root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    """Pure read-only zero-write Stage-5 obligations preview."""
    root_path = Path(root).resolve()
    _owner._validate_file_id(operation_id, "operation_id")
    raw = _owner._read_bytes(root_path, request_ref)
    assert raw is not None
    request = _owner.journal.validate_operation_request(raw)
    _owner._require(
        request["operation_id"] == operation_id,
        operation_id,
        request["operation_id"],
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    _snapshot, frozen, semantics = _owner.build(root_path, request, read_operation_id=None)
    return {
        "schema_version": _owner.PREVIEW_SCHEMA,
        "producer": _owner.PRODUCER,
        "status": "previewed",
        "operation_id": operation_id,
        "plan_id": frozen["allocations"]["plan_id"],
        "binding_revision": frozen["allocations"]["binding_revision"],
        "scope_ids": frozen["scope_ids"],
        "frozen_digest": _owner.codec.canonical_digest(frozen),
        "has_public_changes": frozen["binding_meta"]["has_public_changes"],
        "public_sync_paths": [e["path"] for e in frozen["binding_meta"]["public_sync_entries"]],
        "task_input_set_digests": _owner.deepcopy(frozen["binding_meta"]["task_input_set_digests"]),
        "target_paths": [t["path"] for t in frozen["targets"]],
        "stage5_semantics": semantics,
        "formal_adoption": False,
        "diagnostics": [],
        **_owner.FLAGS,
    }
