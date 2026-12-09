"""Adoption review entrypoints."""

from __future__ import annotations

from pathlib import Path


def _review_preview(_owner, root, request, *, seal, compensation_delivery):
    if request['schema_version'] == _owner.journal.COMPENSATION_REQUEST:
        import _b_route_compensation as compensation
        return compensation.review_preview(root, request, seal=seal, delivery=compensation_delivery)
    _owner.require(compensation_delivery is None, 'compensation-only delivery selection', compensation_delivery)
    _owner.require('review_profile' not in request, 'fresh expanded-semantics.v3 review belongs to real R56 owner; R55 historical consumption is separate', request.get('operation_id'))
    import _b_route_adoption_review as review
    from _b_route_operation_scope import initialize_lock_namespace, scope_guard
    operation_id = request['operation_id']
    inventory = _owner.journal.operation_inventory(root)
    _owner.validate_operations(inventory)
    subject_path = _owner.safe_path(root, review.location(operation_id) + '/subject.json')
    saved = review.read_subject(root, operation_id) if subject_path.exists() else None
    if saved:
        _owner.require(_owner.codec.canonical_digest(saved['request']) == _owner.codec.canonical_digest(review.request_body(request)),
                'same original review request', operation_id, _owner.codec.ReasonCode.CONFLICT)
        request = saved['request']
    _owner.require(not seal or saved is not None, 'existing complete review subject', operation_id,
            _owner.codec.ReasonCode.FILE_NOT_FOUND)
    initialize_lock_namespace(root)
    review.initialize_namespace(root)
    with _owner.capture_completed(root, request['material'], request['review_ref']) as snapshot:
        proposal = {'operation_id': operation_id, 'frozen': {'allocations': saved['preview']['allocations']}} if saved else None
        allocations = _owner.propose_allocations(snapshot, request['material']['identity_alignment'], inventory, proposal)
        frozen = _owner.build_frozen(snapshot, request, allocations)
        subject = review.make_subject(snapshot, request, frozen)
        _owner.require(saved is None or _owner.codec.canonical_digest(subject) == _owner.codec.canonical_digest(saved),
                'same current review subject and concrete preview', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
        proof = review.produce_proof(root, operation_id) if seal else None
        if proof is not None:
            review.bind_review_support(snapshot, proof['files'], operation_id)
        def persist():
            _owner._committed(snapshot)
            current = _owner.journal.operation_inventory(root)
            _owner.validate_operations(current)
            _owner.propose_allocations(snapshot, request['material']['identity_alignment'], current,
                                {'operation_id': operation_id, 'frozen': {'allocations': allocations}})
            _owner.require(_owner.codec.canonical_digest(review.make_subject(snapshot, request, frozen)) == _owner.codec.canonical_digest(subject),
                    'same review context under complete scopes', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
            snapshot.verify()
            home = review.location(operation_id)
            for name, data in review.adoption_review_artifacts(subject, root=root).items():
                review.write_once(root, home + '/' + name, data)
            if seal:
                return {'status': 'reviewed', 'host_review_ref': review.seal(root, operation_id, proof), **_owner.FLAGS}
            return review.prepared_review_response(root, operation_id, subject, _owner.FLAGS)
        with scope_guard(root, frozen['scope_ids'], prepare_under_lease=persist, operation_id=operation_id) as result:
            return result


def prepare_review(_owner, root, *, operation_id, request_ref, compensation_delivery):
    root = Path(root).resolve()
    request = _owner.journal.validate_operation_request(_owner.safe_path(root, request_ref).read_bytes())
    _owner.require(request['operation_id'] == operation_id, operation_id, request['operation_id'], _owner.codec.ReasonCode.CONFLICT)
    _owner.require('host_review_ref' not in request, 'review source without a circular self reference', operation_id)
    return _owner._review_preview(root, request, compensation_delivery=compensation_delivery)


def preflight_segmented_compensation(_owner, root, *, operation_id, request_ref, compensation_delivery):
    root=Path(root).resolve()
    request=_owner.journal.validate_operation_request(_owner.safe_path(root,request_ref).read_bytes())
    _owner.require(request['operation_id']==operation_id and request['schema_version']==_owner.journal.COMPENSATION_REQUEST
            and 'host_review_ref' not in request,'fresh explicit compensation segment preflight',operation_id)
    import _b_route_compensation as compensation
    return compensation.review_preview(root,request,delivery=compensation_delivery,segmented_preflight=True)


def segmented_compensation_review(_owner, root, *, operation_id, stage, request_ref, model_request_budget):
    import _b_route_compensation as compensation
    from _b_route_compensation_review_profiles import PUBLISHED
    root=Path(root).resolve()
    if stage=='prepare':
        request=_owner.journal.validate_operation_request(_owner.safe_path(root,request_ref).read_bytes())
    else:
        import _b_route_qualified_compensation_review_v2 as qualified
        request=qualified.read_subject(root,operation_id)['request']
    _owner.require(request['operation_id']==operation_id and request['schema_version']==_owner.journal.COMPENSATION_REQUEST
        and 'host_review_ref' not in request,'fresh source for explicit segmented review',operation_id)
    return compensation.review_preview(root,request,delivery=PUBLISHED.name('delivery'),segmented_action=stage,model_request_budget=model_request_budget)


def complete_review(_owner, root, *, operation_id):
    import _b_route_adoption_review as review
    root = Path(root).resolve()
    subject = review.read_subject(root, operation_id)
    return _owner._review_preview(root, subject['request'], seal=True)


def repair_segmented_compensation_review(
    _owner, root, *, operation_id, stage, original_source_root, model_request_budget,
    authorization_source,
):
    import _b_route_compensation as compensation
    return compensation.repair_segmented_review(Path(root).resolve(),operation_id=operation_id,stage=stage,
        original_source_root=original_source_root,model_request_budget=model_request_budget,
        authorization_source=authorization_source)
