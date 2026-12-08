"""Stage5 obligations reservation entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_stage5_obligations_reservation_persist as _reservation_persist


def _find_prepared_operation(_owner, root, operation_id, request, reserve_only):
    inv = _owner.journal.operation_inventory(root)
    existing = next((row for row in inv if row["operation_id"] == operation_id), None)
    _owner._require(
        not reserve_only or existing is not None,
        "existing prepared stage5_obligations operation",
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
            "same ID and complete request for stage5_obligations",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
    return inv, existing


def _check_existing_frozen_binding(_owner, operation_id, frozen, existing):
    existing_targets = existing["frozen"]["targets"]
    _owner._require(
        len(frozen["targets"]) == len(existing_targets)
        and frozen["allocations"] == existing["frozen"]["allocations"]
        and frozen["scope_ids"] == existing["frozen"]["scope_ids"]
        and frozen["binding_meta"]["public_sync_entries"]
        == existing["frozen"]["binding_meta"]["public_sync_entries"]
        and frozen["binding_meta"]["task_input_set_digests"]
        == existing["frozen"]["binding_meta"]["task_input_set_digests"],
        "unchanged frozen stage5_obligations operation between prepare and reserve",
        operation_id,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    for cur_t, old_t in zip(frozen["targets"], existing_targets):
        _owner._require(
            cur_t["path"] == old_t["path"]
            and cur_t["before_raw_digest"] == old_t["before_raw_digest"]
            and cur_t["after_raw_digest"] == old_t["after_raw_digest"],
            "unchanged immutable targets between prepare and reserve",
            cur_t["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )
    frozen = existing["frozen"]
    return frozen


def _choose_leased_operation(_owner, root, operation_id, request, request_raw, frozen, reserve_only):
    current = _owner.journal.operation_inventory(root)
    live_existing = next((row for row in current if row["operation_id"] == operation_id), None)
    _owner._require(
        not reserve_only or live_existing is not None,
        "existing prepared stage5_obligations operation under lease",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    if live_existing is not None:
        _owner._require(
            live_existing["request_digest"] == _owner.codec.canonical_digest(request)
            and live_existing["frozen"] == frozen,
            "unchanged persisted stage5_obligations operation under lease",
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
    return current, live_existing, value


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
    inv, existing = _find_prepared_operation(_owner, root, operation_id, request, reserve_only)
    if existing is not None:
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
    if existing is not None:
        frozen = _check_existing_frozen_binding(_owner, operation_id, frozen, existing)

    with _owner.op_scope.business_guard(root, frozen["scope_ids"], operation_id=operation_id):
        snapshot.verify()
        current, live_existing, value = _choose_leased_operation(_owner,
            root, operation_id, request, request_raw, frozen, reserve_only,
        )
        return _reservation_persist._persist_leased_binding(_owner,
            root, operation_id, snapshot, current, live_existing, value, reserve_only, semantics,
        )


def prepare(_owner, root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    root_path = Path(root).resolve()
    raw = _owner._read_bytes(root_path, request_ref)
    assert raw is not None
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
