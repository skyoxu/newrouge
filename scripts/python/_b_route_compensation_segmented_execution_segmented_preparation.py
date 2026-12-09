"""Segmented preparation."""

from __future__ import annotations

def prepare(_owner, root, derived):
    """Freeze a fresh explicit execution plan; never a budget/model action."""
    subject=derived.subject;home=_owner._home(subject)
    _owner.need(not _owner._exists(root,home+'/w/prompt.txt') and not _owner._exists(root,home+'/review.json'),
         'fresh segmented route cannot reinterpret an old single-turn review')
    spec=_owner._spec(derived);plan=_owner._plan(subject,derived.packet,spec)
    policy,pins=_owner.review.policy_observations();_owner.need(policy==subject['policy_identity'],'same actual source policy')
    values={'subject.json':_owner.review.raw(subject),'materials.json':_owner.review.raw(derived.packet['materials']),
        'roles.json':_owner.review.raw(derived.packet['roles']),'presentation.json':_owner.review.raw(derived.packet['presentation']),
        'historical-auth.json':derived.freeze_auth(),'segmented/source-pins.json':_owner.review.raw(pins),_owner.MARKER:_owner.review.raw(plan)}
    reports=[]
    for row,node in zip(spec,plan['nodes'],strict=True):
        directory=_owner._dir(home,node)
        values['segmented/nodes/'+str(node['ordinal']).zfill(3)+'/base-prompt.txt']=row['base_prompt'].encode('utf-8')
        try:
            _prompt,_schema_value,_request_value,report=_owner._request(subject,derived.packet,plan,node,row['base_prompt'],[])
            reports.append({'node_id':node['node_id'],'status':'literal_ready; actual prefix measured before dispatch','measurement':report})
        except _owner.codec.CodecError as error:
            reports.append({'node_id':node['node_id'],'status':'blocked','diagnostic':error.diagnostic.to_dict()})
    derived.recheck()
    _owner.need(_owner.review.policy_observations()==(policy,pins),'unchanged checked source at plan publication')
    for name,data in values.items():
        if name != _owner.MARKER:
            _owner.review.write_once(root,home+'/'+name,data)
    _owner.review.write_once(root,home+'/'+_owner.MARKER,values[_owner.MARKER])
    return {'status':'blocked' if any(r['status']=='blocked' for r in reports) else 'review_segmented_prepared',
        'operation_id':subject['operation_id'],'plan_ref':home+'/'+_owner.MARKER,'nodes':reports,
        'model_dispatched':False,'budget_claim':_owner.BUDGET_CLAIM,'model_request_budget':None,'host_review_ref':None,
        'formal_adoption':False,'readiness':False,'runtime_verified':False}
