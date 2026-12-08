"""Adoption operation run."""

from __future__ import annotations

from pathlib import Path


def _run(_owner, root, operation_id, request_raw, *, reserve_only):
    from _b_route_operation_scope import initialize_lock_namespace, scope_guard
    import _b_route_adoption_review as host_review
    root = Path(root).resolve()
    _owner.codec.validate_business_id(operation_id)
    request = _owner.journal.validate_operation_request(request_raw)
    if request['schema_version'] == _owner.journal.COMPENSATION_REQUEST:
        import _b_route_compensation as compensation
        return compensation.run(root, operation_id, request_raw, reserve_only=reserve_only)
    _owner.require(request['operation_id'] == operation_id, operation_id, request['operation_id'], _owner.codec.ReasonCode.CONFLICT)
    inventory = _owner.journal.operation_inventory(root)
    _owner.validate_operations(inventory)
    existing = next((row for row in inventory if row['operation_id'] == operation_id), None)
    if existing:
        _owner.require(existing['request_digest'] == _owner.codec.canonical_digest(request),
                'same ID and complete request', operation_id, _owner.codec.ReasonCode.CONFLICT)
        # Canonical-equivalent request formatting must not change the original
        # target serializer's object order or any frozen after bytes.
        request = existing['frozen']['request']
        request_raw = _owner.base64.b64decode(existing['request_raw_base64'], validate=True)
    _owner.require(not reserve_only or existing is not None, 'original prepared operation', operation_id,
            _owner.codec.ReasonCode.FILE_NOT_FOUND)
    if 'host_review_ref' not in request and 'origin_profile' not in request['material']:
        # Preserve the useful native pending diagnostic without acquiring any
        # activity lease. A selected marker never substitutes for host review.
        import _b_route_planning_runtime as runtime
        run = runtime.run_location(root, request['material']['planner'], request['material']['run_id'])
        state_path = _owner.safe_path(root, (run / 'run.json').relative_to(root).as_posix())
        if state_path.is_file():
            state = _owner.codec.strict_json_loads(state_path.read_bytes())
            _owner.require(state.get('selection_status') == 'selected', 'complete selected 3B run',
                    state.get('selection_status'), _owner.codec.ReasonCode.UNPUBLISHED)
    subject, review_refs = host_review.verify_saved(root, request)
    # Use the reviewed serializer order, preserving frozen after-byte identities
    # under a canonical-equivalent request reformat.
    request = {**subject['request'], 'host_review_ref': request['host_review_ref']}
    initialize_lock_namespace(root)
    with _owner.capture_completed(root, request['material'], request['review_ref']) as snapshot:
        proposal = existing or {'operation_id': operation_id, 'frozen': {'allocations': subject['preview']['allocations']}}
        allocations = _owner.propose_allocations(snapshot, request['material']['identity_alignment'], inventory, proposal)
        frozen = _owner.build_frozen(snapshot, request, allocations)
        _owner.require(_owner.codec.canonical_digest(host_review.make_subject(snapshot, request, frozen)) == _owner.codec.canonical_digest(subject),
                'current native proof, request, preview and host review', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
        original_frozen = _owner.deepcopy(frozen)
        host_review.bind_review_support(snapshot, review_refs, operation_id)
        frozen['authority_refs'] = sorted([*frozen['authority_refs'], *review_refs], key=lambda row: row['path'])
        if existing:
            # References and targets belong to the original immutable operation.
            _owner.require(_owner.codec.canonical_digest(frozen) == _owner.codec.canonical_digest(existing['frozen']),
                    'unchanged frozen operation and proof closure', operation_id,
                    _owner.codec.ReasonCode.INPUT_STALE)
        def persist():
            _owner._committed(snapshot)
            current = _owner.journal.operation_inventory(root)
            _owner.validate_operations(current)
            # UUIDs above are proposals, not durable assignments. Recheck the
            # complete claim under the acquired lease before persisting it.
            proposal = existing or {'operation_id': operation_id, 'frozen': {'allocations': allocations}}
            checked = _owner.propose_allocations(snapshot, request['material']['identity_alignment'], current, proposal)
            _owner.require(_owner.codec.canonical_digest(checked) == _owner.codec.canonical_digest(allocations),
                    'same proposed allocations under lease', checked, _owner.codec.ReasonCode.INPUT_STALE)
            _owner.require(_owner.codec.canonical_digest(host_review.make_subject(snapshot, request, original_frozen))
                    == _owner.codec.canonical_digest(subject), 'same reviewed context under lease', operation_id,
                    _owner.codec.ReasonCode.INPUT_STALE)
            snapshot.verify()
            for row in _owner.journal.active_operation_inventory(root):
                _owner.require(row['operation_id'] == operation_id or not
                        (set(row['frozen']['scope_ids']) & set(frozen['scope_ids'])),
                        'no overlapping durable pending operation', row['operation_id'], _owner.codec.ReasonCode.PENDING)
            prepared = _owner.journal.prepare_operation(root, operation_id=operation_id,
                request_raw=request_raw, frozen=frozen)
            return _owner.journal.reserve_operation(root, operation_id=operation_id) if reserve_only else prepared
        with scope_guard(root, frozen['scope_ids'], prepare_under_lease=persist, operation_id=operation_id) as envelope:
            return _owner._result(envelope)
