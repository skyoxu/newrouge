"""Segmented dispatch loop."""

from __future__ import annotations

def _execute_persisted_segmented_plan(
    _owner, subject, root, operation_id, derived, home, plan, packet, prefix, dispatch_attempts,
    publication_only, model_request_budget,
):
    for node in plan['nodes']:
        derived.recheck()
        _owner.need(_owner.review.policy_identity()==plan['source_policy'],'unchanged current source before node replay/dispatch')
        directory=_owner._dir(home,node)
        if _owner._exists(root,directory+'/completed.json'):
            prefix.append(_owner._replay(root,subject,plan,packet,node,prefix));continue
        if _owner._exists(root,directory+'/intent.json'):
            return {'status':'blocked','reason':'pending_or_unknown_requires_original_outcome_reconciliation',
                'node_id':node['node_id'],'automatic_retry':False,'model_dispatched':dispatch_attempts>0,
                'runner_dispatch_attempts':dispatch_attempts}
        if publication_only:return {'status':'ready','next_node':node['node_id'],'model_dispatched':False,'runner_dispatch_attempts':0}
        if model_request_budget is None:
            return {'status':'blocked','reason':'authorization_required','next_node':node['node_id'],
                'required_lifetime_logical_calls':len(plan['nodes']),'model_dispatched':False,'runner_dispatch_attempts':0,
                'budget_claim':_owner.BUDGET_CLAIM}
        _owner.need(type(model_request_budget) is int and model_request_budget>=len(plan['nodes']),
             'explicit operator logical call ceiling covers the entire finite plan; no implicit allowance')
        if _owner._exists(root,home+'/'+_owner.ADMISSION):
            _owner.need(_owner._saved_admission(root,subject,plan)['model_request_budget']==model_request_budget,
                 'same lifetime call ceiling on continuation; no reset or topup')
        base=_owner._read(root,directory+'/base-prompt.txt').decode('utf-8')
        prompt,schema,request,report=_owner._request(subject,packet,plan,node,base,prefix)
        identity=_owner._identity(plan,node,prefix,request,schema,report);key=_owner.codec.canonical_digest(identity)
        active_runner=_owner._official_runner(root=root)
        _owner.need(all(_owner._provider_ok(active_runner.name,r['evidence']['runtime_configuration']['provider']) for r in prefix),
             'consistent official runner provider across segmented nodes')
        _owner._write(root,home+'/'+_owner.ADMISSION,{'schema_version':_owner.DELIVERY+'.call-limit','operation_id':operation_id,
            'plan_digest':plan['plan_digest'],'model_request_budget':model_request_budget,'claim':_owner.BUDGET_CLAIM})
        admission_ref=_owner._ref(root,home+'/'+_owner.ADMISSION)
        workspace=_owner.review.path(root,directory+'/w')
        for name,data in {'w/prompt.txt':prompt.encode('utf-8'),'w/schema.json':_owner._schema_bytes(schema),
            'request.txt':request.encode('utf-8'),'measurement.json':_owner.review.raw(report)}.items():
            _owner.review.write_once(root,directory+'/'+name,data)
        _owner.need({p.name for p in workspace.iterdir()}=={'prompt.txt','schema.json'},'unchanged complete input files')
        # One fixed node has one permanent consumed intent. Failed/unknown
        # attempts remain occupied and never gain another call by reentry.
        _owner._write(root,directory+'/intent.json',{'schema_version':_owner.DELIVERY,'key':key,'identity':identity,'admission':admission_ref})
        try:
            _owner.need(_owner._read(root,directory+'/request.txt')==request.encode('utf-8')
                and _owner._read(root,directory+'/w/prompt.txt')==prompt.encode('utf-8')
                and _owner._read(root,directory+'/w/schema.json')==_owner._schema_bytes(schema)
                and {p.name for p in workspace.iterdir()}=={'prompt.txt','schema.json'},'unchanged complete input files')
            dispatch_attempts+=1
            _owner.run_isolated_model(active_runner,workspace=workspace,
                prompt_path=workspace/'prompt.txt',output_path=workspace/'output.json',timeout_sec=_owner.TIMEOUT,
                wall_timeout_sec=_owner.TIMEOUT+30,output_schema=workspace/'schema.json',model_request_budget=1,
                execution_log=_owner.review.path(root,directory+'/execution.json'),suppress_bytecode=True,reasoning_effort='high')
            execution=_owner._json(root,directory+'/execution.json');output=_owner._read(root,directory+'/w/output.json')
            receipt=_owner.receipt_from(execution)
            expected_model=_owner._expected_node_model(active_runner.name,root)
            _owner.validate_execution(workspace,execution,receipt,expected_model,output,prompt=_owner._frame(prompt,schema),schema=schema,
                               require_runtime=True,expected_reasoning_effort='high')
            derived.recheck()
            _owner.need(_owner.review.policy_identity()==plan['source_policy'],'unchanged current source after node execution')
            evidence=receipt['model_identity_evidence'][0]
            _owner._verdict(_owner.codec.strict_json_loads(output),schema,node)
            _owner.need(_owner._provider_ok(active_runner.name,evidence['model_provider']) and evidence['thread_id'] not in
                set(subject['native_threads'])|{r['evidence']['thread_id'] for r in prefix}
                and evidence['turn_id'] not in set(subject['native_turns'])|{r['evidence']['turn_id'] for r in prefix}
                and all(r['evidence']['runtime_configuration']['model']==evidence['model']
                        and r['evidence']['runtime_configuration']['provider']==evidence['model_provider'] for r in prefix),
                'independent official high/no-tools node thread, turn, provider, and consistent model')
            result={'schema_version':_owner.DELIVERY,'node_id':node['node_id'],'identity':identity,'admission':admission_ref,
                'outcome':{'output_digest':_owner.codec.raw_digest(output),'execution_digest':_owner.codec.raw_digest(_owner._read(root,directory+'/execution.json'))},
                'evidence':{'thread_id':evidence['thread_id'],'turn_id':evidence['turn_id'],
                'protocol_digest':evidence['protocol_sha256'],'runtime_configuration':{'model':evidence['model'],
                'provider':evidence['model_provider'],'reasoning_effort':'high'},'provider_actual_model':'unknown','physical_requests':'unknown'}}
            _owner._write(root,directory+'/result.json',result)
            _owner._write(root,directory+'/completed.json',_owner._ref(root,directory+'/result.json'))
        except BaseException as error:
            _owner._write(root,directory+'/unknown.json',{'schema_version':_owner.DELIVERY,'key':key,'error_type':type(error).__name__})
            raise
        prefix.append(_owner._replay(root,subject,plan,packet,node,prefix))
    return {'status':'review_segmented_executed','completed_nodes':len(prefix),'model_dispatched':dispatch_attempts>0,
            'runner_dispatch_attempts':dispatch_attempts,'physical_provider_requests':'unknown',
            'budget_claim':_owner.BUDGET_CLAIM,'host_review_ref':None}
