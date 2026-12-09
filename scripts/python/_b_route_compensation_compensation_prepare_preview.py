"""Compensation prepare preview."""

from __future__ import annotations

def _review_preview_body(_owner, root, request, *, seal, delivery, segmented_preflight, segmented_action, model_request_budget):
    from _b_route_operation_scope import business_guard, writer_boundary
    _owner.require(type(request) is dict and type(request.get('operation_id')) is str,
            'valid compensation review request', type(request).__name__, _owner.codec.ReasonCode.INVALID_TYPE)
    _owner.require(not seal or delivery is None, 'saved delivery inferred only during review completion', delivery)
    _owner.require(not (segmented_preflight and segmented_action is not None),
            'mutually exclusive segmented preflight and execution action', segmented_action,
            _owner.codec.ReasonCode.INVALID_ARGUMENT)
    _owner.require(model_request_budget is None or segmented_action == 'execute',
            'model_request_budget only on segmented execute', model_request_budget,
            _owner.codec.ReasonCode.INVALID_ARGUMENT)
    _owner.require(not segmented_preflight or (not seal and delivery==_owner.profiles.PUBLISHED.name('delivery')),
            'explicit published-history offline segmented preflight',delivery)
    root = _owner.Path(root).absolute()
    saved_path = _owner.review.path(root, _owner.review.location(request['operation_id']) + '/subject.json')
    saved = _owner.review.read_subject(root, request['operation_id']) if saved_path.exists() else None
    profile = _owner.profiles.subject(saved) if saved and saved['schema_version'] in (_owner.profiles.ORIGINAL.name('subject'),_owner.profiles.PUBLISHED.name('subject')) else _owner.profiles.ORIGINAL
    if saved is None and delivery == _owner.profiles.PUBLISHED.name('delivery'):
        profile = _owner.profiles.PUBLISHED
    snapshot, frozen = _owner.build(root, request, allocations=saved['preview']['allocations'] if saved else None,review_profile=profile)
    with business_guard(root, frozen['scope_ids'], operation_id=request['operation_id'], review_only=True):
        snapshot, checked = _owner.build(root, request, allocations=frozen['allocations'],review_profile=profile)
        _owner.require(checked == frozen, 'same compensation preview under complete business scopes', request['operation_id'])
        subject = _owner.make_subject(snapshot, request, frozen)
        _owner.require(saved is None or saved == subject, 'unchanged complete review subject', request['operation_id'],
                _owner.codec.ReasonCode.INPUT_STALE)
        if seal:
            _owner.require(saved is not None, 'original independent review subject', request['operation_id'])
            # Full protocol replay happens outside metadata/WRITER.
            proof = _owner.review.produce_proof(root, request['operation_id'])
            for ref in proof['files']:
                snapshot.ref(ref)
        from _b_route_qualified_compensation_dispatch import for_subject
        qualified=for_subject(subject)
        if subject['schema_version'] == qualified.SUBJECT:
            _owner.require(seal or delivery == qualified.DELIVERY,
                    'explicit qualified delivery selection for actual qualified ancestry', delivery)
        else:
            _owner.require(delivery not in ('newrouge.b-route-qualified-compensation-review-delivery.v1',
                                    'newrouge.b-route-qualified-compensation-review-delivery.v2'),
                    'legacy ancestry retains legacy v3/v4 delivery', delivery)
        if segmented_preflight:
            # No business review is prepared/sealed and no old one-turn proof is
            # emitted. The adapter saves its own offline plan and input archive.
            import _b_route_compensation_segments as segments
            derived=qualified.model_packet(root,subject)
            result=segments.prepare(root,derived)
            snapshot.verify()
            return result
        if segmented_action is not None:
            from _b_route_compensation_segmented_execution import prepare as segment_prepare,execute as segment_execute
            _owner.require(segmented_action in ('prepare','execute','resume') and not seal
                and subject['schema_version']==_owner.profiles.PUBLISHED.name('subject'),
                'explicit published-history segmented execution action',segmented_action)
            derived=qualified.model_packet(root,subject)
            result=(segment_prepare(root,derived) if segmented_action=='prepare' else
                segment_execute(root,subject['operation_id'],publication_only=segmented_action=='resume',derived=derived,model_request_budget=model_request_budget))
            snapshot.verify()
            return result
        artifacts = None if seal else _owner.review.review_artifacts(root, subject, delivery=delivery)
        qualified.bind_action(snapshot)
        policy, pins = _owner.review.policy_observations()
        _owner.require(policy == subject['policy_identity'], 'same materials/decoder policy', request['operation_id'], _owner.codec.ReasonCode.INPUT_STALE)
        def unchanged():
            snapshot.verify()
            from _b_route_frozen_native_reader import _safe
            _owner.require(all(_owner.codec.raw_digest(_safe(_owner.Path(name)).read_bytes()) == digest for name, digest in pins.items()),
                    'same checked review policy resources at short boundary', request['operation_id'], _owner.codec.ReasonCode.INPUT_STALE)
        with writer_boundary(root, recheck=unchanged):
            if seal:
                value = {'status': 'reviewed', 'host_review_ref': _owner.review.seal(root, request['operation_id'], proof), **_owner.FLAGS}
                if subject['schema_version'] == qualified.SUBJECT:
                    value.update(subject_schema=qualified.SUBJECT, review_delivery=qualified.DELIVERY, review_claim=qualified.CLAIM)
                    from _b_route_compensation_segmented_execution import PROOF as SEGMENTED_PROOF,DELIVERY as SEGMENTED_DELIVERY,REPAIR_PROOF
                    if proof['schema_version']==SEGMENTED_PROOF:value['review_delivery']=SEGMENTED_DELIVERY
                    elif proof['schema_version']==REPAIR_PROOF:
                        from _b_route_compensation_review_repair import DELIVERY as REPAIR_DELIVERY
                        value['review_delivery']=REPAIR_DELIVERY
                return value
            return _owner._persist_review(root, subject, artifacts)
