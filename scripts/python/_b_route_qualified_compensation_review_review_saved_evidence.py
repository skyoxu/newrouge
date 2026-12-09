"""Review saved evidence."""

from __future__ import annotations

def _verify_saved(_owner, root, request):
    ref=request.get('host_review_ref');home=_owner.review.location(request['operation_id'])
    _owner.review.shape(ref,('path','schema_version','raw_digest'),'qualified proof reference')
    _owner.need(ref['path']==home+'/review.json' and ref['schema_version']==_owner.PROOF,'exact owned new proof family/path')
    data=_owner.review.path(root,ref['path']).read_bytes();_owner.need(_owner.codec.raw_digest(data)==ref['raw_digest'],'exact actual new proof raw')
    proof=_owner.codec.strict_json_loads(data)
    _owner.need(data==_owner.raw(proof),'new owner canonical actual proof raw bytes')
    _owner.review.shape(proof,('schema_version','operation_id','subject_digest','policy_identity','mode','evidence','files',
        'claim','materials_digest','roles_digest','presentation_digest','historical_auth_digest','request_raw_digest','delivery'),
        'closed qualified proof')
    subject=_owner.read_subject(root,request['operation_id'])
    _owner.need(proof['schema_version']==_owner.PROOF and proof['operation_id']==request['operation_id']
         and proof['mode']==_owner.MODE and proof['delivery']==_owner.DELIVERY and proof['claim']==_owner.CLAIM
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
    _owner.need(value['schema_version']==_owner.PROOF and value['operation_id']==operation_id
         and value['policy_identity']==_owner.review.policy_identity(),'same actual qualified proof/current policy')
    _owner._proof_shape(value)
    # Writer receives only produce_proof's fully checked result, as the original
    # owner does; no model/native/codec replay is moved into the short writer.
    home=_owner.review.location(operation_id);_owner.review.write_once(root,home+'/review.json',_owner.raw(value))
    return {'path':home+'/review.json','schema_version':_owner.PROOF,'raw_digest':_owner.codec.raw_digest(_owner.raw(value))}


def bind_action(_owner, snapshot):
    graph=_owner._ACTION.get()
    if graph is None:return
    root=str(_owner.Path(snapshot.root).absolute())
    values=snapshot._qualified_history_handles
    for key,handle in graph['histories'].items():
        if key[0]!=root:continue
        _owner.need(type(handle) in (_owner.original_host.AuthenticatedHistory,_owner.SavedHistory,_owner.LegacyHistory),
             'genuine actual historical owner handles only')
        if all(v.identity()!=handle.identity() for v in values):values.append(handle)
