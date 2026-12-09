"""Chapter4 binding reserve write."""

from __future__ import annotations


def _write_reserved_operation(_owner, root, value, current, live_existing, snapshot, operation_id):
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
        "complete persisted chapter4_binding operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    return persisted


def _record_reservation(_owner, root, operation_id, reserve_only, persisted, semantics):
    event_log = _owner.append_event(
        root,
        operation_id,
        "reserve" if reserve_only else "prepare",
        persisted["state"],
        {
            "plan_id": persisted["frozen"]["allocations"]["plan_id"],
            "binding_revision": persisted["frozen"]["allocations"]["binding_revision"],
            "has_public_changes": persisted["frozen"]["refinement"]["has_public_changes"],
            "chapter7_required": persisted["frozen"]["refinement"]["chapter7_required"],
            "frozen_digest": persisted["frozen_digest"],
        },
    )
    return _owner._result(persisted, semantics=semantics, event_log=event_log)
