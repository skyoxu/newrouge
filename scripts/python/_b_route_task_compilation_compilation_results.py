"""Task compilation compilation results."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_task_compilation_compilation_leased_value as _compilation_leased_value
import _b_route_task_compilation_compilation_run_inputs as _compilation_run_inputs


def _result(_owner, envelope: dict[str, Any], *, event_log: str | None) -> dict[str, Any]:
    res = {
        "producer": _owner.PRODUCER,
        "operation_id": envelope["operation_id"],
        "state": envelope["state"],
        "scope_ids": envelope["frozen"]["scope_ids"],
        "request_digest": envelope["request_digest"],
        "frozen_digest": envelope["frozen_digest"],
        "allocations": envelope["frozen"]["allocations"],
        "resume_ref": _owner.journal._operation_ref(envelope["operation_id"]),
        "chapter4_5_required": True,
        "chapter6_authorized": False,
        "formal_adoption": False,
        "diagnostics": [],
        **_owner.FLAGS,
    }
    if event_log is not None:
        res["event_log"] = event_log
    return res


def public(_owner, function):
    @_owner.wraps(function)
    def checked(root, *, operation_id, **kwargs):
        try:
            return function(root, operation_id=operation_id, **kwargs)
        except _owner.codec.CodecError as error:
            diagnostic = error.diagnostic
            if diagnostic.entity_id is None and type(operation_id) is str:
                diagnostic = _owner.replace(diagnostic, entity_id=operation_id)
            raise _owner.codec.CodecError(diagnostic) from error
        except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
            _owner._fail(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                "complete governed task compilation evidence",
                f"{type(error).__name__}: {error}",
                operation_id=operation_id if type(operation_id) is str else None,
            )

    return checked


def _run(_owner, root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool) -> dict[str, Any]:
    root, request, inv, existing = _compilation_run_inputs._read_compilation_request_and_inventory(_owner,
        root, operation_id, request_raw, reserve_only,
    )
    if existing is not None:
        _owner._require(
            existing["schema_version"] == _owner.OPERATION_SCHEMA,
            _owner.OPERATION_SCHEMA,
            existing["schema_version"],
            _owner.codec.ReasonCode.CONFLICT,
            operation_id=operation_id,
        )
        _owner._require(
            existing["request_digest"] == _owner.codec.canonical_digest(request),
            "same ID and complete request for task_compilation",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            operation_id=operation_id,
        )
        if _owner.commit.validate_local(root, existing) is not None:
            return _owner._result(existing)
        request = existing["frozen"]["request"]
        request_raw = _owner.base64.b64decode(existing["request_raw_base64"], validate=True)

    _owner.op_scope.initialize_lock_namespace(root)
    snapshot, frozen = _owner.build(
        root,
        request,
        allocations=existing["frozen"]["allocations"] if existing is not None else None,
        inventory_ops=inv,
    )
    if existing is not None:
        frozen = _compilation_run_inputs._reuse_exact_frozen_compilation(_owner, existing, frozen, operation_id)

    with _owner.op_scope.business_guard(root, frozen["scope_ids"], operation_id=operation_id):
        snapshot.verify()
        current, live_existing, value = _compilation_leased_value._make_leased_compilation_value(_owner,
            root, operation_id, snapshot, frozen, request, request_raw, reserve_only,
        )
        return _compilation_leased_value._persist_leased_compilation(_owner, root, operation_id, snapshot, current, live_existing, value, reserve_only)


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
        operation_id=operation_id,
    )
    return _owner._run(
        root_path,
        operation_id,
        _owner.base64.b64decode(envelope["request_raw_base64"], validate=True),
        reserve_only=True,
    )
