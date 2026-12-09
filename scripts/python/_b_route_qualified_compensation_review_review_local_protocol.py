"""Review local protocol."""

from __future__ import annotations

def _protocol(_owner, root, subject, buffers, schema):
    from _planning_execution_binding import receipt_from,validate_execution
    _owner.need(buffers['w/schema.json']==_owner.raw(schema),'exact original strict schema bytes')
    text=buffers['w/prompt.txt'].decode('utf-8')
    _owner.need(text.startswith(_owner.DELIVERY+' '),'explicit saved qualified route hint')
    request=_owner.review._runner_frame(text,schema)
    _owner.need(buffers['request.txt']==request.encode('utf-8'),'exact full saved wrapper/schema/request')
    execution=_owner.codec.strict_json_loads(buffers['execution.json'])
    _owner.need(execution.get('command')==_owner.review.runner_command(root,subject['operation_id']),'exact actual unchanged runner command')
    receipt=receipt_from(execution);output=buffers['w/output.json']
    validate_execution(_owner.review.path(root,_owner.review.location(subject['operation_id'])+'/w'),execution,receipt,'auto',output,
        prompt=request,schema=schema,require_runtime=True,expected_reasoning_effort='high')
    evidence=receipt['model_identity_evidence'][0]
    _owner.need(evidence['model_provider']=='openai' and evidence['thread_id'] not in subject['native_threads'],
         'official independent qualified high/no-tools review')
    _owner.check_verdict(subject,_owner.codec.strict_json_loads(output),schema=schema)
    return {'thread_id':evidence['thread_id'],'turn_id':evidence['turn_id'],
        'protocol_digest':evidence['protocol_sha256'],'runtime_configuration':{
        'model':evidence['model'],'provider':evidence['model_provider'],'reasoning_effort':'high'},
        'provider_actual_model':'unknown','physical_requests':'unknown'}


def _inputs(_owner, root, subject, *, proof):
    root=_owner.Path(root).absolute();home=_owner.review.location(subject['operation_id'])
    buffers={name:_owner.review.path(root,home+'/'+name).read_bytes() for name in _owner.support_names()}
    _owner.need(buffers['subject.json']==_owner.raw(subject),'same actual private saved subject bytes')
    packet={'schema_version':_owner.materials.PACKET,'presentation':_owner.codec.strict_json_loads(buffers['presentation.json']),
        'roles':_owner.codec.strict_json_loads(buffers['roles.json']),'materials':_owner.codec.strict_json_loads(buffers['materials.json'])}
    import _b_route_compact_literal as compact
    work=compact._work(None)
    b=_owner._bindings_from_packet(subject,packet,work=work)
    schema=_owner.schema_from_bindings(subject,b)
    evidence=_owner._protocol(root,subject,buffers,schema)
    refs=[{'path':home+'/'+name,'schema_version':'raw.bytes.v1','raw_digest':_owner.codec.raw_digest(buffers[name])}
        for name in _owner.support_names()]
    if proof is not None:
        _owner.need(proof['files']==refs and proof['request_raw_digest']==_owner.codec.raw_digest(buffers['request.txt'])
             and all(proof[k]==b[k] for k in ('claim','materials_digest','roles_digest','presentation_digest','historical_auth_digest'))
             and _owner.same(proof['evidence'],evidence),'complete actual new proof/support/runtime binding')
    return _owner._SavedInputs(_owner._MINT,root,subject,buffers,proof,refs,evidence,work)


def _complete(_owner, inputs):
    with _owner.action():
        d=_owner.model_packet(inputs.root,inputs.subject,context=inputs)
        expected=_owner.artifacts(inputs.root,inputs.subject,packet=d,delivery=_owner.DELIVERY)
        _owner.need(all(inputs.buffers[k]==v for k,v in expected.items()),
             'complete rederived new prompt/schema/request/materials/roles/presentation/private-auth buffers')
        d.recheck()
        return d


def produce_proof(_owner, root, operation_id):
    subject=_owner.read_subject(root,operation_id);inputs=_owner._inputs(root,subject)
    d=_owner._complete(inputs);b=_owner.bindings(subject,d)
    return {'schema_version':_owner.PROOF,'operation_id':operation_id,'subject_digest':_owner.codec.canonical_digest(subject),
        'policy_identity':subject['policy_identity'],'mode':_owner.MODE,'evidence':inputs.evidence,'files':inputs.refs,
        **{k:b[k] for k in ('claim','materials_digest','roles_digest','presentation_digest','historical_auth_digest')},
        'request_raw_digest':_owner.codec.raw_digest(inputs.buffers['request.txt']),'delivery':_owner.DELIVERY}
