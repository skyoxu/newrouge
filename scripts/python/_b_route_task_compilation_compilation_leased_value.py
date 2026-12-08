"""Task compilation compilation leased value."""

from __future__ import annotations


def _make_leased_compilation_value(_owner, root, operation_id, snapshot, frozen, request, request_raw, reserve_only):
    current = _owner.journal.operation_inventory(root)
    live_existing = next((row for row in current if row["operation_id"] == operation_id), None)
    _owner._require(
        not reserve_only or live_existing is not None,
        "existing prepared task compilation operation under lease",
        operation_id,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        operation_id=operation_id,
    )
    if live_existing is not None:
        _owner._require(
            live_existing["request_digest"] == _owner.codec.canonical_digest(request)
            and live_existing["frozen"] == frozen,
            "unchanged persisted task compilation operation under lease",
            operation_id,
            _owner.codec.ReasonCode.CONFLICT,
            operation_id=operation_id,
        )
        new_state = "reserved" if (reserve_only or live_existing["state"] == "reserved") else live_existing["state"]
        value = {**live_existing, "state": new_state}
    else:
        # Recheck ID and binding_revision allocations under lock against live inventory
        # without re-entering business_guard (snapshot.verify() already pins all files/projections).
        locked_triplet = _owner._load_triplet(snapshot)
        locked_preview = snapshot.ref(request["preview_ref"])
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
                    operation_id=operation_id,
                )
        locked_allocated, _locked_base = _owner._allocate_permanent_ids(
            triplet=locked_triplet,
            view_deltas=locked_preview["view_deltas"],
            inventory_ops=current,
            operation_id=operation_id,
            existing_allocations=frozen["allocations"],
        )
        _owner._require(
            locked_allocated == frozen["allocations"]["task_ids"],
            "unchanged allocations under lease",
            operation_id,
            _owner.codec.ReasonCode.INPUT_STALE,
            operation_id=operation_id,
        )
        value = _owner.journal.draft_operation(root, request_raw=request_raw, frozen=frozen)
    return current, live_existing, value


def _persist_leased_compilation(_owner, root, operation_id, snapshot, current, live_existing, value, reserve_only):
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
            operation_id=operation_id,
        )

    with _owner.op_scope.writer_boundary(root, recheck=unchanged):
        if live_existing != value:
            _owner.journal._operation_write(root, value, current, verify=False)
    persisted = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner._require(
        persisted == value,
        "complete persisted task compilation operation",
        operation_id,
        _owner.codec.ReasonCode.CONFLICT,
        operation_id=operation_id,
    )
    event_log = _owner.append_event(
        root,
        operation_id,
        "reserve" if reserve_only else "prepare",
        persisted["state"],
        {
            "plan_id": persisted["frozen"]["allocations"]["plan_id"],
            "binding_revision": persisted["frozen"]["allocations"]["binding_revision"],
            "allocated_task_count": len(persisted["frozen"]["allocations"]["task_ids"]),
            "frozen_digest": persisted["frozen_digest"],
        },
    )
    return _owner._result(persisted, event_log=event_log)
