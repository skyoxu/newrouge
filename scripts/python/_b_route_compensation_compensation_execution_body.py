"""Compensation execution body."""

from __future__ import annotations

def _run_body(_owner, root, operation_id, request_raw, *, reserve_only):
    from _b_route_operation_scope import business_guard, writer_boundary
    root = _owner.Path(root).absolute()
    request = _owner.journal.validate_operation_request(request_raw)
    _owner.require(request['operation_id'] == operation_id, 'exact compensation owner', operation_id)
    existing = next((row for row in _owner.journal.operation_inventory(root) if row['operation_id'] == operation_id), None)
    _owner.require(not reserve_only or existing is not None, 'original prepared compensation', operation_id)
    if existing:
        _owner.require(existing['request_digest'] == _owner.codec.canonical_digest(request), 'same ID and complete request', operation_id)
        request = existing['frozen']['request']
        request_raw = _owner.base64.b64decode(existing['request_raw_base64'], validate=True)
    subject, support = _owner.review.verify_saved(root, request)
    profile = _owner.profiles.subject(subject) if subject['schema_version'] in (_owner.profiles.ORIGINAL.name('subject'),_owner.profiles.PUBLISHED.name('subject')) else _owner.profiles.ORIGINAL
    snapshot, frozen = _owner.build(root, _owner.review.request_body(request), allocations=subject['preview']['allocations'],review_profile=profile)
    _owner.require(_owner.make_subject(snapshot, _owner.review.request_body(request), frozen) == subject,
            'complete current-before, original effects and independent review', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
    import _b_route_qualified_compensation_dispatch as qualified
    qualified.bind_action(snapshot)
    frozen['request'] = _owner.deepcopy(request)
    for ref in support:
        snapshot.ref(ref)
    frozen['authority_refs'] = sorted([*frozen['authority_refs'], *support], key=lambda row: row['path'])
    _owner.require(existing is None or existing['frozen'] == frozen, 'unchanged original frozen compensation', operation_id)
    with business_guard(root, frozen['scope_ids'], operation_id=operation_id, compensation_frozen=frozen):
        snapshot.verify()
        current = _owner.journal.operation_inventory(root)
        _owner.adoption.validate_operations(current)
        live_existing = next((row for row in current if row['operation_id'] == operation_id), None)
        _owner.require(not reserve_only or live_existing is not None, 'original prepared compensation', operation_id)
        if live_existing is not None:
            _owner.require(live_existing['request_digest'] == _owner.codec.canonical_digest(request),
                    'same ID and complete request', operation_id)
            _owner.require(live_existing['frozen'] == frozen, 'unchanged original frozen compensation', operation_id)
        # Do complete inventory/proof checking before acquiring global writer.
        captured = {_owner.journal._operation_ref(row['operation_id']): _owner.codec.read_reference_bytes(root,
            _owner.journal._operation_ref(row['operation_id'])) for row in current}
        index = _owner.journal.OPERATION_STORE + '/pending.json'
        index_path = _owner.journal._operation_path(root, index)
        index_raw = index_path.read_bytes() if index_path.exists() else None
        if live_existing is not None:
            new_state = 'reserved' if (reserve_only or live_existing['state'] == 'reserved') else live_existing['state']
            value = {**live_existing, 'state': new_state}
        else:
            value = _owner.journal.draft_operation(root, request_raw=request_raw, frozen=frozen)
        def unchanged():
            snapshot.verify()
            _owner.require(all(_owner.codec.read_reference_bytes(root, name) == raw for name, raw in captured.items())
                    and (index_path.read_bytes() if index_path.exists() else None) == index_raw,
                    'same complete operation/index allocation claim at short boundary', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
        with writer_boundary(root, recheck=unchanged):
            if live_existing != value:
                _owner.journal._operation_write(root, value, current, verify=False)
        _owner.require(_owner.journal.read_operation(root, operation_id=operation_id) == value,
                'complete persisted operation/index after short write', operation_id)
        return {**_owner.adoption._result(value), 'producer': 'compensation', **_owner.FLAGS}
