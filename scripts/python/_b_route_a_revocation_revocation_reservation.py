"""Revocation reservation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_revocation_preparation_input(_owner, root, operation_id, request_raw, reserve_only):
    root = _owner.observability._validate_root(root)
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
        "existing prepared a_revocation operation",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    return root, request, existing


def _build_revocation_under_scope(_owner, root, operation_id, request, existing, outer_scopes, gate_report):
    read_op = operation_id if existing is not None else None
    snapshot, frozen = _owner.build(
        root,
        request,
        read_operation_id=read_op,
        gate_report=gate_report,
        require_scope_leases=True,
        _leases_already_held=True,
    )
    _owner._require(
        set(frozen["scope_ids"]) <= set(outer_scopes),
        outer_scopes,
        frozen["scope_ids"],
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    if existing is not None:
        _owner._require(
            frozen["allocations"] == existing["frozen"]["allocations"]
            and frozen["scope_ids"] == existing["frozen"]["scope_ids"]
            and frozen["targets"] == existing["frozen"]["targets"]
            and frozen["revocation_meta"] == existing["frozen"]["revocation_meta"],
            "unchanged frozen a_revocation operation between prepare and reserve",
            operation_id,
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=operation_id,
        )
        frozen = existing["frozen"]
    return snapshot, frozen


def _refresh_revocation_state_under_scope(
    _owner, root, operation_id, request, request_raw, reserve_only, outer_scopes, snapshot, frozen,
):
    snapshot.verify()
    _owner.op_scope._new_pending(root, tuple(frozen["scope_ids"]), operation_id, None)
    for other_active in _owner.journal.active_operation_inventory(root):
        other_id = other_active.get("operation_id")
        if other_id != operation_id and (set(other_active["frozen"]["scope_ids"]) & set(outer_scopes)):
            _owner._fail(
                _owner.codec.ReasonCode.PENDING,
                "nonoverlapping active B-route operation across applicable lease scopes",
                other_id,
                entity_id=operation_id,
                resume_ref=_owner.journal._operation_ref(str(other_id)),
            )
    current = _owner.journal.operation_inventory(root)
    live_existing = next((row for row in current if row["operation_id"] == operation_id), None)
    _owner._require(
        not reserve_only or live_existing is not None,
        "existing prepared a_revocation operation under lease",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=operation_id,
    )
    if live_existing is not None:
        _owner._require(
            live_existing["request_digest"] == _owner.codec.canonical_digest(request)
            and live_existing["frozen"] == frozen,
            "unchanged persisted a_revocation operation under lease",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        new_state = "reserved" if (reserve_only or live_existing["state"] == "reserved") else live_existing["state"]
        value = {**live_existing, "state": new_state}
    else:
        _owner.op_scope._new_pending(root, tuple(frozen["scope_ids"]), operation_id, None)
        value = _owner.journal.draft_operation(root, request_raw=request_raw, frozen=frozen)
    return current, live_existing, value


def _write_and_reverify_prepared_revocation(
    _owner, root, operation_id, snapshot, current, live_existing, value,
):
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
        "complete persisted a_revocation operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    return _owner._op_result(persisted)


def _run_prepare_or_reserve(_owner, root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool, gate_report: dict[str, Any] | None, _leases_held: bool) -> dict[str, Any]:
    root, request, existing = _validate_revocation_preparation_input(
        _owner, root, operation_id, request_raw, reserve_only,
    )
    if existing is None:
        _owner._check_existing_receipt_collision_or_clean_noop(
            root, operation_id, request["action"], allow_clean_clone_noop=False,
        )
    else:
        _owner._require(
            existing["schema_version"] == _owner.OPERATION_SCHEMA,
            _owner.OPERATION_SCHEMA,
            existing["schema_version"],
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        _owner._require(
            existing["request_digest"] == _owner.codec.canonical_digest(request),
            "same ID and complete request for a_revocation",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        if _owner.commit.validate_local(root, existing) is not None:
            return _owner._op_result(existing)
        request = existing["frozen"]["request"]
        request_raw = _owner.base64.b64decode(existing["request_raw_base64"], validate=True)

    _owner.op_scope.initialize_lock_namespace(root)
    outer_scopes = _owner._revocation_scope_ids(root)
    guard = (
        _owner.nullcontext()
        if _leases_held
        else _owner.op_scope.business_guard(root, outer_scopes, review_only=True)
    )
    with guard:
        snapshot, frozen = _build_revocation_under_scope(
            _owner, root, operation_id, request, existing, outer_scopes, gate_report,
        )

        current, live_existing, value = _refresh_revocation_state_under_scope(
            _owner, root, operation_id, request, request_raw, reserve_only, outer_scopes, snapshot,
            frozen,
        )

        return _write_and_reverify_prepared_revocation(
            _owner, root, operation_id, snapshot, current, live_existing, value,
        )


def prepare(_owner, root: Path | str, *, operation_id: str, request: dict[str, Any] | bytes, gate_report: dict[str, Any] | None) -> dict[str, Any]:
    raw = request if type(request) is bytes else _owner.projection.serialized(request)
    return _owner._run_prepare_or_reserve(
        _owner.Path(root).resolve(), operation_id, raw, reserve_only=False, gate_report=gate_report,
    )


def reserve(_owner, root: Path | str, *, operation_id: str, gate_report: dict[str, Any] | None) -> dict[str, Any]:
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
        gate_report=gate_report,
    )
