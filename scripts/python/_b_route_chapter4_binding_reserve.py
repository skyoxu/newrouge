"""Chapter4 binding reserve."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter4_binding_reserve_write as _reserve_write


def _verify_existing_reservation(_owner, existing, frozen, operation_id):
    if existing is not None:
        existing_targets = existing["frozen"]["targets"]
        _owner._require(
            len(frozen["targets"]) == len(existing_targets)
            and frozen["allocations"] == existing["frozen"]["allocations"]
            and frozen["scope_ids"] == existing["frozen"]["scope_ids"]
            and frozen["refinement"]["public_sync_entries"]
            == existing["frozen"]["refinement"]["public_sync_entries"],
            "unchanged frozen chapter4_binding operation between prepare and reserve",
            operation_id,
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )
        for cur_t, old_t in zip(frozen["targets"], existing_targets):
            _owner._require(
                cur_t["path"] == old_t["path"] and cur_t["verification_mode"] == old_t["verification_mode"],
                "same target sequence between prepare and reserve",
                cur_t["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=operation_id,
            )
            if cur_t["verification_mode"] == "immutable_bytes":
                _owner._require(
                    cur_t["before_raw_digest"] == old_t["before_raw_digest"]
                    and cur_t["after_raw_digest"] == old_t["after_raw_digest"],
                    "unchanged immutable formal targets between prepare and reserve",
                    cur_t["path"],
                    _owner.codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                )
            else:
                _owner._require(
                    cur_t["before_projection_digest"] == old_t["before_projection_digest"]
                    and cur_t["after_projection_digest"] == old_t["after_projection_digest"],
                    "unchanged triplet definition projection between prepare and reserve",
                    cur_t["path"],
                    _owner.codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                )
        frozen = existing["frozen"]
    return frozen


def _persist_under_business_lease(_owner, root, request, request_raw, frozen, operation_id, reserve_only, snapshot):
    snapshot.verify()
    current = _owner.journal.operation_inventory(root)
    live_existing = next((row for row in current if row["operation_id"] == operation_id), None)
    _owner._require(
        not reserve_only or live_existing is not None,
        "existing prepared chapter4_binding operation under lease",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    if live_existing is not None:
        _owner._require(
            live_existing["request_digest"] == _owner.codec.canonical_digest(request)
            and live_existing["frozen"] == frozen,
            "unchanged persisted chapter4_binding operation under lease",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        new_state = "reserved" if (reserve_only or live_existing["state"] == "reserved") else live_existing["state"]
        value = {**live_existing, "state": new_state}
    else:
        locked_plan_id = frozen["allocations"]["plan_id"]
        locked_binding_rev = frozen["allocations"]["binding_revision"]
        for other in current:
            if other["operation_id"] == operation_id:
                continue
            other_claim = other["frozen"]["allocations"]
            if (
                other_claim.get("plan_id") == locked_plan_id
                and other_claim.get("binding_revision") == locked_binding_rev
            ):
                _owner._fail(
                    _owner.codec.ReasonCode.CONFLICT,
                    "unique monotonic binding_revision under lease",
                    locked_binding_rev,
                    entity_id=operation_id,
                )
        value = _owner.journal.draft_operation(root, request_raw=request_raw, frozen=frozen)
    return _reserve_write._write_reserved_operation(_owner, root, value, current, live_existing, snapshot, operation_id)


def _result(
    _owner,
    envelope: dict[str, Any],
    *,
    semantics: dict[str, Any] | None,
    event_log: str | None,
) -> dict[str, Any]:
    refinement = envelope["frozen"]["refinement"]
    res = {
        "producer": _owner.PRODUCER,
        "operation_id": envelope["operation_id"],
        "state": envelope["state"],
        "scope_ids": envelope["frozen"]["scope_ids"],
        "request_digest": envelope["request_digest"],
        "frozen_digest": envelope["frozen_digest"],
        "allocations": envelope["frozen"]["allocations"],
        "has_public_changes": refinement["has_public_changes"],
        "public_sync_paths": [e["path"] for e in refinement["public_sync_entries"]],
        "chapter7_required": refinement["chapter7_required"],
        "resume_ref": _owner.journal._operation_ref(envelope["operation_id"]),
        "formal_adoption": False,
        "diagnostics": [],
        **_owner.FLAGS,
    }
    if semantics is not None:
        res["stage4_semantics"] = semantics
    if event_log is not None:
        res["event_log"] = event_log
    return res


def preview(_owner, root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    """Pure read-only zero-write Chapter 4 refinement preview."""
    root_path = Path(root).resolve()
    _owner._validate_file_id(operation_id, "operation_id")
    raw = _owner._read_bytes(root_path, request_ref)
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
        "has_public_changes": frozen["refinement"]["has_public_changes"],
        "public_sync_paths": [e["path"] for e in frozen["refinement"]["public_sync_entries"]],
        "chapter7_required": frozen["refinement"]["chapter7_required"],
        "target_paths": [t["path"] for t in frozen["targets"]],
        "stage4_semantics": semantics,
        "formal_adoption": False,
        "diagnostics": [],
        **_owner.FLAGS,
    }


def _run(_owner, root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool) -> dict[str, Any]:
    root = Path(root).resolve()
    _owner._validate_file_id(operation_id, "operation_id")
    request = _owner.journal.validate_operation_request(request_raw)
    _owner._require(
        request.get("schema_version") == _owner.REQUEST_SCHEMA and request.get("producer") == _owner.PRODUCER,
        _owner.REQUEST_SCHEMA,
        request.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    _owner._require(
        request["operation_id"] == operation_id,
        operation_id,
        request["operation_id"],
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    inv = _owner.journal.operation_inventory(root)
    existing = next((row for row in inv if row["operation_id"] == operation_id), None)
    _owner._require(
        not reserve_only or existing is not None,
        "existing prepared chapter4_binding operation",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    if existing is not None:
        _owner._require(
            existing["schema_version"] == _owner.OPERATION_SCHEMA,
            _owner.OPERATION_SCHEMA,
            existing["schema_version"],
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        _owner._require(
            existing["request_digest"] == _owner.codec.canonical_digest(request),
            "same ID and complete request for chapter4_binding",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        if _owner.commit.validate_local(root, existing) is not None:
            return _owner._result(existing)
        request = existing["frozen"]["request"]
        request_raw = _owner.base64.b64decode(existing["request_raw_base64"], validate=True)

    _owner.op_scope.initialize_lock_namespace(root)
    read_op = operation_id if existing is not None else None
    snapshot, frozen, semantics = _owner.build(
        root,
        request,
        allocations=existing["frozen"]["allocations"] if existing is not None else None,
        inventory_ops=inv,
        read_operation_id=read_op,
    )
    frozen = _verify_existing_reservation(_owner, existing, frozen, operation_id)

    with _owner.op_scope.business_guard(root, frozen["scope_ids"], operation_id=operation_id):
        persisted = _persist_under_business_lease(_owner,
            root, request, request_raw, frozen, operation_id, reserve_only, snapshot,
        )
        return _reserve_write._record_reservation(_owner, root, operation_id, reserve_only, persisted, semantics)


def prepare(_owner, root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    root_path = Path(root).resolve()
    raw = _owner._read_bytes(root_path, request_ref)
    return _owner._run(root_path, operation_id, raw, reserve_only=False)


def reserve(_owner, root: Path | str, *, operation_id: str) -> dict[str, Any]:
    root_path = Path(root).resolve()
    envelope = _owner.journal.read_operation(root_path, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA,
        _owner.OPERATION_SCHEMA,
        envelope["schema_version"],
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    return _owner._run(
        root_path,
        operation_id,
        _owner.base64.b64decode(envelope["request_raw_base64"], validate=True),
        reserve_only=True,
    )
