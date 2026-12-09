"""Segmented replay."""

from __future__ import annotations

def _replay(_owner, root, subject, plan, packet, node, prefix):
    home=_owner._home(subject);directory=_owner._dir(home,node);workspace=_owner.review.path(root,directory+'/w')
    base=_owner._read(root,directory+'/base-prompt.txt').decode('utf-8')
    prompt,schema,request,report=_owner._request(subject,packet,plan,node,base,prefix)
    identity=_owner._identity(plan,node,prefix,request,schema,report)
    _owner._saved_admission(root,subject,plan);admission_ref=_owner._ref(root,home+'/'+_owner.ADMISSION)
    intent=_owner._json(root,directory+'/intent.json');key=_owner.codec.canonical_digest(identity)
    _owner.need(intent=={'schema_version':_owner.DELIVERY,'key':key,'identity':identity,'admission':admission_ref},'original exact pending intent')
    _owner.need(_owner._read(root,directory+'/w/prompt.txt')==prompt.encode('utf-8')
        and _owner._read(root,directory+'/w/schema.json')==_owner._schema_bytes(schema)
        and _owner._read(root,directory+'/request.txt')==request.encode('utf-8')
        and _owner._read(root,directory+'/measurement.json')==_owner.review.raw(report),'complete original node inputs and remeasured wrapper')
    execution=_owner._json(root,directory+'/execution.json');output=_owner._read(root,directory+'/w/output.json')
    cmd_tokens=execution.get('command') if isinstance(execution.get('command'),list) else []
    recorded_runners=[_owner.Path(t).name for t in cmd_tokens if isinstance(t,str) and _owner.Path(t).name in ('codex_isolated_model_runner.py','gemini_isolated_model_runner.py')]
    _owner.need(len(recorded_runners)==1 and execution['command']==_owner._command(workspace,runner=recorded_runners[0],root=root),'exact official single-request runner argv')
    receipt=_owner.receipt_from(execution)
    expected_model=_owner._expected_node_model(recorded_runners[0],root)
    _owner.validate_execution(workspace,execution,receipt,expected_model,output,prompt=_owner._frame(prompt,schema),schema=schema,
                       require_runtime=True,expected_reasoning_effort='high')
    evidence=receipt['model_identity_evidence'][0]
    threads=set(subject['native_threads'])|{r['evidence']['thread_id'] for r in prefix}
    turns=set(subject['native_turns'])|{r['evidence']['turn_id'] for r in prefix}
    _owner.need(_owner._provider_ok(recorded_runners[0],evidence['model_provider']) and evidence['thread_id'] not in threads
         and evidence['turn_id'] not in turns
         and all(r['evidence']['runtime_configuration']['model']==evidence['model']
                 and r['evidence']['runtime_configuration']['provider']==evidence['model_provider'] for r in prefix),
         'official high/no-tools thread, turn, provider, and consistent model independent of all ancestors and nodes')
    verdict=_owner.codec.strict_json_loads(output);_owner._verdict(verdict,schema,node)
    outcome={'output_digest':_owner.codec.raw_digest(output),'execution_digest':_owner.codec.raw_digest(_owner._read(root,directory+'/execution.json'))}
    result={'schema_version':_owner.DELIVERY,'node_id':node['node_id'],'identity':identity,'admission':admission_ref,
        'outcome':outcome,'evidence':{'thread_id':evidence['thread_id'],'turn_id':evidence['turn_id'],
        'protocol_digest':evidence['protocol_sha256'],'runtime_configuration':{'model':evidence['model'],
        'provider':evidence['model_provider'],'reasoning_effort':'high'},'provider_actual_model':'unknown','physical_requests':'unknown'}}
    _owner.need(_owner._read(root,directory+'/result.json')==_owner.review.raw(result),'exact original verified node result')
    result_ref=_owner._ref(root,directory+'/result.json')
    _owner.need(_owner._json(root,directory+'/completed.json')==result_ref,'durable completed node publication')
    return {'node_id':node['node_id'],'result_digest':result_ref['raw_digest'],'verdict':verdict,'evidence':result['evidence']}


def verify_current_plan(_owner, root, derived):
    spec=_owner._spec(derived);plan=_owner._plan(derived.subject,derived.packet,spec);home=_owner._home(derived.subject)
    _owner.need(_owner._read(root,home+'/'+_owner.MARKER)==_owner.review.raw(plan),'same genuine owner-derived dependency partition before dispatch')
    for row,node in zip(spec,plan['nodes'],strict=True):
        _owner.need(_owner._read(root,_owner._dir(home,node)+'/base-prompt.txt')==row['base_prompt'].encode('utf-8'),
             'same complete actual closure originals before dispatch')
    for name in ('materials','roles','presentation'):
        _owner.need(_owner._read(root,home+'/'+name+'.json')==_owner.review.raw(derived.packet[name]),'same complete current '+name)
    _owner.need(_owner._read(root,home+'/historical-auth.json')==derived.freeze_auth(),'same actual historical verification')
    derived.recheck()


def _saved_admission(_owner, root, subject, plan):
    value=_owner._json(root,_owner._home(subject)+'/'+_owner.ADMISSION)
    _owner.review.shape(value,('schema_version','operation_id','plan_digest','model_request_budget','claim'),'logical call limit')
    _owner.need(value['schema_version']==_owner.DELIVERY+'.call-limit' and value['operation_id']==subject['operation_id']
        and value['plan_digest']==plan['plan_digest'] and value['claim']==_owner.BUDGET_CLAIM
        and type(value['model_request_budget']) is int and value['model_request_budget']>=len(plan['nodes']),
        'same operation-lifetime limit; no fiscal or old-owner identity claim')
    return value
