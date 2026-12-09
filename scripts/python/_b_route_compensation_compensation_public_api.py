"""Compensation public api."""

from __future__ import annotations

def review_preview(_owner, root, request, *, seal, delivery, segmented_preflight, segmented_action, model_request_budget):
    from _b_route_qualified_compensation_dispatch import action
    with action():
        return _owner._review_preview_body(root, request, seal=seal, delivery=delivery,segmented_preflight=segmented_preflight,
                                   segmented_action=segmented_action,model_request_budget=model_request_budget)


def repair_segmented_review(_owner, root, *, operation_id, stage, original_source_root, model_request_budget, authorization_source):
    """Explicit one-review continuation, under the existing business/coordination locks."""
    from _b_route_qualified_compensation_dispatch import action
    from _b_route_operation_scope import business_guard
    from _mvg_capability_checkpoint import coordinator_lock
    import _b_route_compensation_review_repair as repair
    import _b_route_qualified_compensation_review_v2 as qualified
    _owner.require(stage in ('prepare','execute','resume'),'known explicit repair stage',stage)
    root=_owner.Path(root).absolute();base=_owner.review.location(operation_id)
    with action():
        saved=(qualified.read_subject(root,operation_id) if stage!='prepare' else
            _owner.codec.strict_json_loads(_owner.review.path(root,base+'/subject.json').read_bytes()))
        _owner.require(type(saved) is dict and type(saved.get('request')) is dict
                and type(saved.get('preview')) is dict and 'allocations' in saved['preview'],
                'valid saved compensation review subject', operation_id)
        request=saved['request']
        _owner.require(request.get('operation_id')==operation_id and request.get('schema_version')==_owner.REQUEST and
            'host_review_ref' not in request,'same original unsealed compensation request',operation_id)
        snapshot,frozen=_owner.build(root,request,allocations=saved['preview']['allocations'],review_profile=_owner.profiles.PUBLISHED)
        with business_guard(root,frozen['scope_ids'],operation_id=operation_id,review_only=True), \
             coordinator_lock(_owner.review.path(root,base)):
            snapshot,checked=_owner.build(root,request,allocations=frozen['allocations'],review_profile=_owner.profiles.PUBLISHED)
            _owner.require(checked==frozen,'same current complete compensation under repair scopes',operation_id)
            subject=_owner.make_subject(snapshot,request,frozen)
            derived=qualified.model_packet(root,subject)
            if stage=='prepare':
                _owner.require(original_source_root is not None and model_request_budget is None and authorization_source is None,
                    'original source DATA only during repair prepare',operation_id)
                result=repair.prepare(root,derived,_owner.Path(original_source_root).absolute())
            else:
                _owner.require(original_source_root is None,'no source replacement during repair execution',operation_id)
                result=repair.execute(root,derived,model_request_budget=model_request_budget,
                    authorization_source=authorization_source,publication_only=stage=='resume')
            snapshot.verify();return result


def run(_owner, root, operation_id, request_raw, *, reserve_only):
    from _b_route_qualified_compensation_dispatch import action
    with action():
        return _owner._run_body(root, operation_id, request_raw, reserve_only=reserve_only)


def commit_context(_owner, root, *, operation_id):
    from _b_route_qualified_compensation_dispatch import action
    with action():
        with _owner._commit_context_body(root, operation_id=operation_id) as value:
            yield value
