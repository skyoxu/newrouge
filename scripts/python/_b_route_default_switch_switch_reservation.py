"""Switch reservation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_or_replay_switch_intent(_owner, root, operation_id, request_raw, reserve_only):
    root = _owner.Path(root).resolve()
    _owner.codec.validate_business_id(operation_id)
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
        "existing prepared policy_switch operation",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    return root, request, existing


def _read_switch_under_preflight_scope(_owner, root, operation_id, request, existing):
    _owner.op_scope.initialize_lock_namespace(root)
    read_op = operation_id if existing is not None else None
    snapshot, frozen = _owner.build(root, request, read_operation_id=read_op)
    if existing is not None:
        _owner._require(
            frozen["allocations"] == existing["frozen"]["allocations"]
            and frozen["scope_ids"] == existing["frozen"]["scope_ids"]
            and frozen["targets"] == existing["frozen"]["targets"],
            "unchanged frozen policy_switch operation between prepare and reserve",
            operation_id,
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )
        frozen = existing["frozen"]
    return snapshot, frozen


def _enter_switch_writer_scope(
    _owner, root, operation_id, request, request_raw, reserve_only, snapshot, frozen,
):
    with _owner.op_scope.business_guard(root, frozen["scope_ids"], operation_id=operation_id):
        snapshot.verify()
        current = _owner.journal.operation_inventory(root)
        live_existing = next((row for row in current if row["operation_id"] == operation_id), None)
        _owner._require(
            not reserve_only or live_existing is not None,
            "existing prepared policy_switch operation under lease",
            operation_id,
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            entity_id=operation_id,
        )
        if live_existing is not None:
            _owner._require(
                live_existing["request_digest"] == _owner.codec.canonical_digest(request)
                and live_existing["frozen"] == frozen,
                "unchanged persisted policy_switch operation under lease",
                operation_id,
                _owner.codec.ReasonCode.CONFLICT,
                entity_id=operation_id,
            )
            new_state = "reserved" if (reserve_only or live_existing["state"] == "reserved") else live_existing["state"]
            value = {**live_existing, "state": new_state}
        else:
            value = _owner.journal.draft_operation(root, request_raw=request_raw, frozen=frozen)

        captured = {
            _owner.journal._operation_ref(row["operation_id"]): _owner.codec.read_reference_bytes(
                root, _owner.journal._operation_ref(row["operation_id"])
            )
            for row in current
        }
        index_rel = _owner.journal.OPERATION_STORE + "/pending.json"
        index_path = _owner.journal._operation_path(root, index_rel)
        index_raw = index_path.read_bytes() if index_path.exists() else None

        def unchanged():
            snapshot.verify()
            _owner._require(
                all(_owner.codec.read_reference_bytes(root, name) == raw for name, raw in captured.items())
                and (index_path.read_bytes() if index_path.exists() else None) == index_raw,
                "same operation/index at short writer boundary",
                operation_id,
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=operation_id,
            )

        with _owner.op_scope.writer_boundary(root, recheck=unchanged):
            if live_existing != value:
                _owner.journal._operation_write(root, value, current, verify=False)
        persisted = _owner.journal.read_operation(root, operation_id=operation_id)
        _owner._require(
            persisted == value,
            "complete persisted policy_switch operation",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        return _owner._op_result(persisted)


def _run_prepare_or_reserve(_owner, root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool) -> dict[str, Any]:
    root, request, existing = _validate_or_replay_switch_intent(
        _owner, root, operation_id, request_raw, reserve_only,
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
            "same ID and complete request for policy_switch",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        if _owner.commit.validate_local(root, existing) is not None:
            return _owner._op_result(existing)
        request = existing["frozen"]["request"]
        request_raw = _owner.base64.b64decode(existing["request_raw_base64"], validate=True)

    snapshot, frozen = _read_switch_under_preflight_scope(_owner, root, operation_id, request, existing)

    return _enter_switch_writer_scope(
        _owner, root, operation_id, request, request_raw, reserve_only, snapshot, frozen,
    )


def prepare(_owner, root: Path | str, *, operation_id: str, request: dict[str, Any] | bytes) -> dict[str, Any]:
    raw = request if type(request) is bytes else _owner.projection.serialized(request)
    return _owner._run_prepare_or_reserve(_owner.Path(root).resolve(), operation_id, raw, reserve_only=False)


def reserve(_owner, root: Path | str, *, operation_id: str) -> dict[str, Any]:
    root_path = _owner.Path(root).resolve()
    envelope = _owner.journal.read_operation(root_path, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA,
        _owner.OPERATION_SCHEMA,
        envelope["schema_version"],
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    return _owner._run_prepare_or_reserve(
        root_path,
        operation_id,
        _owner.base64.b64decode(envelope["request_raw_base64"], validate=True),
        reserve_only=True,
    )


def commit_context(_owner, root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute."""
    root = _owner.Path(root).resolve()
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner._require(
        envelope["schema_version"] == _owner.OPERATION_SCHEMA
        and envelope.get("frozen", {}).get("producer") == _owner.PRODUCER
        and envelope["state"] == "reserved",
        "reserved policy_switch operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    snapshot, checked_frozen = _owner.build(root, envelope["frozen"]["request"], read_operation_id=operation_id)
    _owner._require(
        checked_frozen["allocations"] == envelope["frozen"]["allocations"]
        and checked_frozen["scope_ids"] == envelope["frozen"]["scope_ids"]
        and checked_frozen["targets"] == envelope["frozen"]["targets"]
        and checked_frozen["switch_meta"] == envelope["frozen"]["switch_meta"],
        "unchanged reserved policy_switch semantics before apply freeze",
        operation_id,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    snapshot.verify()
    yield snapshot, envelope
