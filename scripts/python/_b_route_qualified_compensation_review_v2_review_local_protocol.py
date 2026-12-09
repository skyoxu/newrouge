"""Review local protocol."""

from __future__ import annotations

def _protocol(_owner, root, subject, buffers, schema):
    from _planning_execution_binding import receipt_from,validate_execution
    _owner.need(buffers['w/schema.json']==_owner.raw(schema),'exact original strict schema bytes')
    text=buffers['w/prompt.txt'].decode('utf-8')
    _owner.need(text.startswith(_owner.profiles.subject(subject).name('delivery')+' '),'explicit saved qualified route hint')
    request=_owner.review._runner_frame(text,schema)
    _owner.need(buffers['request.txt']==request.encode('utf-8'),'exact full saved wrapper/schema/request')
    execution=_owner.codec.strict_json_loads(buffers['execution.json'])
    expected_cmd=_owner.review.runner_command(root,subject['operation_id'])
    actual_cmd=execution.get('command')
    if actual_cmd!=expected_cmd:
        from _isolated_runner_registry import OFFICIAL_RUNNER_SCRIPTS
        from _planning_skill_common import _runner_prefix
        workspace_dir=_owner.review.path(root,_owner.review.location(subject['operation_id'])+'/w')
        allowed_cmds=[[*_runner_prefix(_owner.Path(_owner.__file__).with_name(name),suppress_bytecode=True),
            '--workspace',str(workspace_dir),'--prompt-file',str(workspace_dir/'prompt.txt'),
            '--output',str(workspace_dir/'output.json'),'--timeout-sec',expected_cmd[expected_cmd.index('--timeout-sec')+1],
            '--output-schema',str(workspace_dir/'schema.json'),'--model-request-budget','1']
            for name in OFFICIAL_RUNNER_SCRIPTS]
        _owner.need(actual_cmd in allowed_cmds,'exact actual unchanged runner command')
    recorded_runner=next((_owner.Path(t).name for t in (actual_cmd or []) if isinstance(t,str) and _owner.Path(t).name in ('codex_isolated_model_runner.py','gemini_isolated_model_runner.py')),'codex_isolated_model_runner.py')
    receipt=receipt_from(execution);output=buffers['w/output.json']
    expected_model=_owner.review._governed_gemini_model(root) if recorded_runner=='gemini_isolated_model_runner.py' else 'auto'
    validate_execution(_owner.review.path(root,_owner.review.location(subject['operation_id'])+'/w'),execution,receipt,expected_model,output,
        prompt=request,schema=schema,require_runtime=True,expected_reasoning_effort='high')
    evidence=receipt['model_identity_evidence'][0]
    expected_providers={'google','gemini','gemini-cli'} if recorded_runner=='gemini_isolated_model_runner.py' else {'openai'}
    _owner.need(evidence['model_provider'] in expected_providers
         and evidence['thread_id'] not in subject['native_threads']
         and evidence['turn_id'] not in subject['native_turns'],
         'official independent qualified high/no-tools review')
    _owner.check_verdict(subject,_owner.codec.strict_json_loads(output),schema=schema)
    return {'thread_id':evidence['thread_id'],'turn_id':evidence['turn_id'],
        'protocol_digest':evidence['protocol_sha256'],'runtime_configuration':{
        'model':evidence['model'],'provider':evidence['model_provider'],'reasoning_effort':'high'},
        'provider_actual_model':'unknown','physical_requests':'unknown'}


def _inputs(_owner, root, subject, *, proof):
    from _b_route_compensation_segmented_execution import selected as is_segmented,inputs as segmented_inputs,PROOFS as SEGMENTED_PROOFS
    if is_segmented(root,subject['operation_id']):
        _owner.need(proof is None or proof.get('schema_version') in SEGMENTED_PROOFS,'explicit segmented saved proof route')
        return segmented_inputs(root,subject,proof=proof)
    root=_owner.Path(root).absolute();home=_owner.review.location(subject['operation_id'])
    buffers={name:_owner.review.path(root,home+'/'+name).read_bytes() for name in _owner.support_names()}
    _owner.need(buffers['subject.json']==_owner.raw(subject),'same actual private saved subject bytes')
    packet={'schema_version':_owner.profiles.subject(subject).name('packet'),'presentation':_owner.codec.strict_json_loads(buffers['presentation.json']),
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
    from _b_route_compensation_segmented_execution import selected as is_segmented,complete_inputs
    if is_segmented(inputs.root,inputs.subject['operation_id']):return complete_inputs(inputs)
    with _owner.action():
        d=_owner.model_packet(inputs.root,inputs.subject,context=inputs)
        expected=_owner.artifacts(inputs.root,inputs.subject,packet=d,delivery=_owner.profiles.subject(inputs.subject).name('delivery'))
        _owner.need(all(inputs.buffers[k]==v for k,v in expected.items()),
             'complete rederived new prompt/schema/request/materials/roles/presentation/private-auth buffers')
        d.recheck()
        return d


def produce_proof(_owner, root, operation_id):
    from _b_route_compensation_segmented_execution import selected as is_segmented,produce_proof as segmented_proof
    if is_segmented(root,operation_id):return segmented_proof(root,operation_id)[0]
    subject=_owner.read_subject(root,operation_id);inputs=_owner._inputs(root,subject)
    d=_owner._complete(inputs);b=_owner.bindings(subject,d)
    return {'schema_version':_owner.profiles.subject(subject).name('proof'),'operation_id':operation_id,'subject_digest':_owner.codec.canonical_digest(subject),
        'policy_identity':subject['policy_identity'],'mode':_owner.profiles.subject(subject).mode,'evidence':inputs.evidence,'files':inputs.refs,
        **{k:b[k] for k in ('claim','materials_digest','roles_digest','presentation_digest','historical_auth_digest')},
        'request_raw_digest':_owner.codec.raw_digest(inputs.buffers['request.txt']),'delivery':_owner.profiles.subject(subject).name('delivery')}
