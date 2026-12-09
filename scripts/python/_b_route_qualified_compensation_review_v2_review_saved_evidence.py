"""Review saved evidence."""

from __future__ import annotations

def _verify_saved(_owner, root, request):
    from _b_route_compensation_segmented_execution import PROOFS as SEGMENTED_PROOFS,verify_saved_private
    if request.get('host_review_ref',{}).get('schema_version') in SEGMENTED_PROOFS:return verify_saved_private(root,request)
    ref=request.get('host_review_ref');home=_owner.review.location(request['operation_id'])
    _owner.review.shape(ref,('path','schema_version','raw_digest'),'qualified proof reference')
    _owner.need(ref['path']==home+'/review.json' and ref['schema_version'] in (_owner.PROOF,_owner.profiles.PUBLISHED.name('proof')),'exact owned new proof family/path')
    data=_owner.review.path(root,ref['path']).read_bytes();_owner.need(_owner.codec.raw_digest(data)==ref['raw_digest'],'exact actual new proof raw')
    proof=_owner.codec.strict_json_loads(data)
    _owner.need(data==_owner.raw(proof),'new owner canonical actual proof raw bytes')
    _owner.review.shape(proof,('schema_version','operation_id','subject_digest','policy_identity','mode','evidence','files',
        'claim','materials_digest','roles_digest','presentation_digest','historical_auth_digest','request_raw_digest','delivery'),
        'closed qualified proof')
    subject=_owner.read_subject(root,request['operation_id'])
    _owner.need(ref['schema_version']==proof['schema_version']==_owner.profiles.subject(subject).name('proof') and proof['operation_id']==request['operation_id']
         and proof['mode']==_owner.profiles.subject(subject).mode and proof['delivery']==_owner.profiles.subject(subject).name('delivery') and proof['claim']==_owner.profiles.subject(subject).claim
         and proof['subject_digest']==_owner.codec.canonical_digest(subject)
         and proof['policy_identity']==subject['policy_identity']
         and _owner.same(subject['request'],_owner.review.request_body(request)),'complete new request/subject/policy/claim binding')
    inputs=_owner._inputs(root,subject,proof=proof);d=_owner._complete(inputs)
    # Include the actual proof raw identity in the final authenticated closure.
    inputs.refs=[ref,*inputs.refs]
    return inputs,d


def verify_saved(_owner, root, request):
    with _owner.action():
        inputs,_=_owner._verify_saved(root,request)
        return _owner.deepcopy(inputs.subject),_owner.deepcopy(inputs.refs)


def seal(_owner, root, operation_id, value):
    from _b_route_compensation_segmented_execution import PROOFS as SEGMENTED_PROOFS
    if value.get('schema_version') in SEGMENTED_PROOFS:
        _owner.need(value['operation_id']==operation_id and value['policy_identity']==_owner.review.policy_identity(),
             'same actual segmented proof/current policy')
        home=_owner.review.location(operation_id);_owner.review.write_once(root,home+'/review.json',_owner.raw(value))
        return {'path':home+'/review.json','schema_version':value['schema_version'],'raw_digest':_owner.codec.raw_digest(_owner.raw(value))}
    _owner.need(value['schema_version'] in (_owner.PROOF,_owner.profiles.PUBLISHED.name('proof')) and value['operation_id']==operation_id
         and value['policy_identity']==_owner.review.policy_identity(),'same actual qualified proof/current policy')
    _owner._proof_shape(value)
    # Writer receives only produce_proof's fully checked result, as the original
    # owner does; no model/native/codec replay is moved into the short writer.
    home=_owner.review.location(operation_id);_owner.review.write_once(root,home+'/review.json',_owner.raw(value))
    return {'path':home+'/review.json','schema_version':value['schema_version'],'raw_digest':_owner.codec.raw_digest(_owner.raw(value))}


def bind_action(_owner, snapshot):
    graph=_owner._ACTION.get()
    if graph is None:return
    root=str(_owner.Path(snapshot.root).absolute())
    values=snapshot._qualified_history_handles
    profile=getattr(snapshot,'review_profile',_owner.profiles.ORIGINAL)
    for key,handle in graph['histories'].items():
        if key[0]!=root or key[3]!=profile.name('subject'):continue
        _owner.need(type(handle) in (*_owner.original_host.AUTHENTICATED_TYPES,_owner.published.PublishedHistoryVerification,_owner.SavedHistory,_owner.LegacyHistory,_owner.previous_owner.SavedHistory,_owner.previous_owner.LegacyHistory),
             'genuine actual historical owner handles only')
        if all(v.identity()!=handle.identity() for v in values):values.append(handle)
