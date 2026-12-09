"""Stage5 obligations reservation persist."""

from __future__ import annotations


def _persist_leased_binding(_owner, root, operation_id, snapshot, current, live_existing, value, reserve_only, semantics):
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
        "complete persisted stage5_obligations operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    event_log = _owner.append_event(
        root,
        operation_id,
        "reserve" if reserve_only else "prepare",
        persisted["state"],
        {
            "plan_id": persisted["frozen"]["allocations"]["plan_id"],
            "binding_revision": persisted["frozen"]["allocations"]["binding_revision"],
            "has_public_changes": persisted["frozen"]["binding_meta"]["has_public_changes"],
            "frozen_digest": persisted["frozen_digest"],
        },
    )
    return _owner._result(persisted, semantics=semantics, event_log=event_log)
