"""Segmented saved plan."""

from __future__ import annotations

def _saved(_owner, root, subject, *, work, packet):
    home=_owner._home(subject);plan=_owner._json(root,home+'/'+_owner.MARKER)
    _owner.need(not _owner._exists(root,home+'/w/prompt.txt'),'no mixed old and segmented inputs')
    _owner.need(plan['subject_digest']==_owner.codec.canonical_digest(subject) and plan['source_policy']==_owner.review.policy_identity()
        and plan['operation_id']==subject['operation_id'],'current exact segmented subject/plan')
    core={k:v for k,v in plan.items() if k!='plan_digest'}
    _owner.need(_owner.codec.canonical_digest(core)==plan['plan_digest'],'complete immutable logical plan')
    if packet is None:
        packet={'schema_version':_owner.PUBLISHED.name('packet'),**{k:_owner._json(root,home+'/'+k+'.json') for k in ('materials','roles','presentation')}}
    _owner.materials.validate(packet,work=work)
    _owner.need(_owner._read(root,home+'/subject.json')==_owner.review.raw(subject),'exact canonical saved private subject bytes')
    policy,pins=_owner.review.policy_observations()
    _owner.need(policy==plan['source_policy'] and _owner._read(root,home+'/segmented/source-pins.json')==_owner.review.raw(pins),'actual current source pins')
    # Structural coverage is checked again; only _complete's genuine owner
    # rederivation can qualify the partition's semantic independence.
    spec=[{k:node[k] for k in ('node_id','dependencies','check_ids','source_paths')}
        | {'base_prompt':_owner._read(root,_owner._dir(home,node)+'/base-prompt.txt').decode('utf-8')} for node in plan['nodes']]
    _owner.need(_owner.review.raw(_owner._plan(subject,packet,spec))==_owner.review.raw(plan),'canonical complete plan/check coverage')
    return home,plan,packet


def _identity(_owner, plan, node, prefix, request, schema, report):
    return {'plan_digest':plan['plan_digest'],'node_id':node['node_id'],'ordinal':node['ordinal'],
        'prefix_digest':_owner._prefix(prefix),'request_digest':_owner.codec.raw_digest(request.encode('utf-8')),
        'schema_digest':_owner.codec.raw_digest(_owner._schema_bytes(schema)),'measurement':report,'source_policy':plan['source_policy'],
        'timeout_sec':_owner.TIMEOUT,'output_reserve':_owner.RESERVE}
