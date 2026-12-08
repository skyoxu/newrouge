"""Task compilation compilation run inputs."""

from __future__ import annotations

from pathlib import Path


def _read_compilation_request_and_inventory(_owner, root, operation_id, request_raw, reserve_only):
    root = Path(root).resolve()
    _owner._validate_file_id(operation_id, "operation_id")
    request = _owner.journal.validate_operation_request(request_raw)
    _owner._require(
        request.get("schema_version") == _owner.REQUEST_SCHEMA and request.get("producer") == _owner.PRODUCER,
        _owner.REQUEST_SCHEMA,
        request.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        operation_id=operation_id,
    )
    _owner._require(
        request["operation_id"] == operation_id,
        operation_id,
        request["operation_id"],
        _owner.codec.ReasonCode.CONFLICT,
        operation_id=operation_id,
    )
    inv = _owner.journal.operation_inventory(root)
    existing = next((row for row in inv if row["operation_id"] == operation_id), None)
    _owner._require(
        not reserve_only or existing is not None,
        "existing prepared task compilation operation",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        operation_id=operation_id,
    )
    return root, request, inv, existing


def _reuse_exact_frozen_compilation(_owner, existing, frozen, operation_id):
    existing_targets = existing["frozen"]["targets"]
    _owner._require(
        len(frozen["targets"]) == len(existing_targets)
        and frozen["allocations"] == existing["frozen"]["allocations"]
        and frozen["scope_ids"] == existing["frozen"]["scope_ids"],
        "unchanged frozen task compilation operation",
        operation_id,
        _owner.codec.ReasonCode.INPUT_STALE,
        operation_id=operation_id,
    )
    for cur_t, old_t in zip(frozen["targets"], existing_targets):
        _owner._require(
            cur_t["path"] == old_t["path"]
            and cur_t["verification_mode"] == old_t["verification_mode"],
            "same target sequence between prepare and reserve",
            cur_t["path"],
            _owner.codec.ReasonCode.INPUT_STALE,
            operation_id=operation_id,
        )
        if cur_t["verification_mode"] == "immutable_bytes":
            _owner._require(
                cur_t["before_raw_digest"] == old_t["before_raw_digest"]
                and cur_t["after_raw_digest"] == old_t["after_raw_digest"],
                "unchanged immutable formal targets between prepare and reserve",
                cur_t["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
                operation_id=operation_id,
            )
        else:
            _owner._require(
                cur_t["before_projection_digest"] == old_t["before_projection_digest"]
                and cur_t["after_projection_digest"] == old_t["after_projection_digest"],
                "unchanged triplet definition projection between prepare and reserve",
                cur_t["path"],
                _owner.codec.ReasonCode.INPUT_STALE,
                operation_id=operation_id,
            )
    frozen = existing["frozen"]
    return frozen
