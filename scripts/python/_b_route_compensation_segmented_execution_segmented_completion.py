"""Segmented completion."""

from __future__ import annotations

def _buffers(_owner, root, home, plan):
    names=[*_owner.STATIC,_owner.ADMISSION]
    for node in plan['nodes']:
        base='segmented/nodes/'+str(node['ordinal']).zfill(3)+'/'
        names += [base+n for n in ('base-prompt.txt','w/prompt.txt','w/schema.json','request.txt','measurement.json',
            'intent.json','execution.json','w/output.json','result.json','completed.json')]
        for auxiliary in ('unknown.json','blocked.json'):
            if _owner._exists(root,home+'/'+base+auxiliary):names.append(base+auxiliary)
    return {name:_owner._read(root,home+'/'+name) for name in names}


def labels(_owner, buffers):
    def role(name):
        if name in ('materials.json','roles.json','presentation.json'):return 'host:'+name[:-5]
        if name=='historical-auth.json':return 'host:historical_auth'
        if name=='subject.json':return 'host:subject'
        if name.endswith('prompt.txt'):return 'host:prompt'
        if name.endswith('schema.json'):return 'host:schema'
        if name.endswith('output.json'):return 'host:output'
        if name.endswith('execution.json'):return 'host:execution'
        return 'host:proof'
    return {name:role(name) for name in buffers}


def inputs(_owner, root, subject, *, proof):
    import _b_route_compensation_review_repair as repair
    if repair.selected(root,subject['operation_id']):return repair.inputs(root,subject,proof=proof)
    work=__import__('_b_route_compact_literal')._work(None)
    home,plan,packet=_owner._saved(root,subject,work=work)
    prefix=[]
    for node in plan['nodes']:prefix.append(_owner._replay(root,subject,plan,packet,node,prefix))
    buffers=_owner._buffers(root,home,plan)
    refs=[{'path':home+'/'+n,'schema_version':'raw.bytes.v1','raw_digest':_owner.codec.raw_digest(data)} for n,data in buffers.items()]
    evidence={'nodes':[r['evidence'] for r in prefix],'scope':'verified_independent_sequence',
        'provider_actual_model':'unknown','physical_requests':'unknown'}
    if proof is not None:
        requests=[_owner._ref(root,_owner._dir(home,n)+'/request.txt') for n in plan['nodes']]
        _owner.need(_owner.review.raw(proof)==_owner.review.raw(_owner._proof_value(subject,packet,plan,refs,evidence,requests)),
             'complete segmented proof/files/evidence binding before saved before-view scope')
    return _owner.qualified._SavedInputs(_owner.qualified._MINT,_owner.Path(root).absolute(),subject,buffers,proof,refs,evidence,work)


def complete_inputs(_owner, saved):
    import _b_route_compensation_review_repair as repair
    if repair.selected(saved.root,saved.subject['operation_id']):return repair.complete_inputs(saved)
    d=_owner.qualified.model_packet(saved.root,saved.subject,context=saved)
    spec=_owner._spec(d);plan=_owner._plan(saved.subject,d.packet,spec);home=_owner._home(saved.subject)
    _owner.need(saved.buffers[_owner.MARKER]==_owner.review.raw(plan),'genuine source rederived complete semantic partition')
    for row,node in zip(spec,plan['nodes'],strict=True):
        _owner.need(saved.buffers['segmented/nodes/'+str(node['ordinal']).zfill(3)+'/base-prompt.txt']==row['base_prompt'].encode('utf-8'),
             'complete genuine owner-derived node originals and global/dependency context')
    for k in ('materials','roles','presentation'):
        _owner.need(saved.buffers[k+'.json']==_owner.review.raw(d.packet[k]),'complete current rederived '+k)
    _owner.need(saved.buffers['historical-auth.json']==d.freeze_auth(),'complete actual private historical byte verification')
    d.recheck();return d


def _proof_value(_owner, subject, packet, plan, refs, evidence, requests):
    p=packet['presentation']
    return {'schema_version':_owner.PROOF,'operation_id':subject['operation_id'],'subject_digest':_owner.codec.canonical_digest(subject),
        'policy_identity':subject['policy_identity'],'delivery':_owner.DELIVERY,'claim':_owner.CLAIM,'history_claim':_owner.PUBLISHED.claim,
        'plan_digest':plan['plan_digest'],'budget_claim':_owner.BUDGET_CLAIM,'requests_digest':_owner.codec.canonical_digest(requests),'evidence':evidence,
        'files':refs,**{k:p[k] for k in ('materials_digest','roles_digest','historical_auth_digest')},
        'presentation_digest':_owner.codec.canonical_digest(p)}


def produce_proof(_owner, root, operation_id, *, proof):
    import _b_route_compensation_review_repair as repair
    if repair.selected(root,operation_id):return repair.produce_proof(root,operation_id,proof=proof)
    subject=_owner.qualified.read_subject(root,operation_id);saved=_owner.inputs(root,subject,proof=proof)
    d=_owner.complete_inputs(saved);_owner.qualified.bindings(subject,d);plan=_owner.codec.strict_json_loads(saved.buffers[_owner.MARKER])
    requests=[_owner._ref(root,_owner._dir(_owner._home(subject),n)+'/request.txt') for n in plan['nodes']]
    value=_owner._proof_value(subject,d.packet,plan,saved.refs,saved.evidence,requests)
    return value,saved,d


def verify_saved_private(_owner, root, request):
    if request['host_review_ref']['schema_version']==_owner.REPAIR_PROOF:
        from _b_route_compensation_review_repair import verify_saved_private as verify_repair
        return verify_repair(root,request)
    ref=request['host_review_ref'];home=_owner.review.location(request['operation_id'])
    _owner.review.shape(ref,('path','schema_version','raw_digest'),'closed owned segmented proof reference')
    _owner.need(ref.get('schema_version')==_owner.PROOF and ref.get('path')==home+'/review.json','exact owned segmented proof reference')
    data=_owner._read(root,ref['path']);_owner.need(_owner.codec.raw_digest(data)==ref['raw_digest'],'exact segmented proof bytes')
    proof=_owner.codec.strict_json_loads(data)
    value,saved,d=_owner.produce_proof(root,request['operation_id'],proof=proof)
    _owner.need(data==_owner.review.raw(value) and _owner.qualified.same(saved.subject['request'],_owner.review.request_body(request)),
         'complete new sequential proof and exact compensation request')
    saved.refs=[ref,*saved.refs];return saved,d
