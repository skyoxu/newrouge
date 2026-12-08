"""Selector recovery metadata apply."""

from __future__ import annotations


def _apply_transaction(_owner, root, value, operations):
    _owner._targets_close(root, value, operations)
    for path, expected in _owner._history_artifacts(root, value, operations).items():
        _owner._append_exact(path, expected)
    for index, (target_ref, before, after) in enumerate(operations):
        target, temporary, _legacy = _owner._operation_paths(root, value, index, target_ref)
        current = _owner.codec.read_reference_bytes(root, target_ref) if _owner.os.path.lexists(target) else None
        _owner.require(current in (before, after), "transaction_target_not_pre_or_postimage:" + target_ref)
        if _owner.os.path.lexists(temporary):
            _owner._remember_prefix(root, value, "o" + str(index), after, _owner._plain_bytes(temporary))
        if current == after:
            continue
        _owner._append_exact(temporary, after)
        current = _owner.codec.read_reference_bytes(root, target_ref) if _owner.os.path.lexists(target) else None
        _owner.require(current in (before, after), "transaction_target_changed_before_replace:" + target_ref)
        if current == after:
            continue
        _owner.os.replace(temporary, target)


def _start_transaction(_owner, root, kind, record, before, after, *, row):
    value = _owner._transaction_value(kind, record, before, after, row)
    path = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1/" + kind + "-transaction.json")
    _owner.require(not _owner._has_transaction(root, kind), "transaction_publication_occupied_reconcile_required")
    anchor = _owner._trusted_anchor(root)
    checked, operations = _owner._validate_transaction(root, kind, anchor, value)
    _owner._targets_close(root, checked, operations)
    _owner._close_sources(root, anchor)
    import _b_route_execution_transition as transition
    transition.validate_transition(root, _owner.codec.strict_json_loads(after))
    _owner._old_files_close(root, anchor, _owner.read(root, _owner.RUN_REF + "/run.json"))
    _owner._durable(path, value, exclusive=True)
    checked, operations = _owner._journal(root, kind, anchor)
    _owner.require(_owner.same(checked, value), "transaction_changed_before_apply")
    _owner._apply_transaction(root, value, operations)
    return value


def _prepared_state(_owner, original, record, reference):
    state = _owner.deepcopy(original)
    state.update(b_route_execution_transition=record["transition"], b_route_execution_history=record["history"],
                 phase="selector-recovery-prepared", selection_status="pending")
    state[_owner.REFERENCE] = reference
    state.pop("selection_block_reason", None)
    state["capability_selection"]["terminal"] = False
    state["capability_selection"]["current"]["stage"] = "selector-recovery-prepared"
    state["capability_selection"]["current"].pop("preparation_error", None)
    return state
