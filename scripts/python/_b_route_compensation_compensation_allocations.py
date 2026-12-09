"""Compensation allocations."""

from __future__ import annotations

def _allocate_compensation_plan_revision(
    _owner, request, inventory, snapshot, bundle, plan_id, current_refs, current_ref, current, selected,
    current_binding, allocations,
):
    task_ids = {row['task_id'] for row in bundle.semantic_frame['task_index']}
    if not task_ids:
        for name in _owner.adoption.TRIPLET.values():
            snapshot.files.pop(name, None)
    all_plans = {ref['entity_id'] for ref in current_refs}
    plan_revisions = [value['revision'] for _, value in snapshot.committed
                      if value['schema_version'] == _owner.adoption.PLAN and value['plan_id'] == plan_id]
    binding_revisions = [value['binding_revision'] for _, value in snapshot.committed
                         if value['schema_version'] == _owner.adoption.BINDING and value['plan_id'] == plan_id]
    for operation in inventory:
        claim = operation['frozen']['allocations']
        if claim['plan_id'] == plan_id and operation['operation_id'] != request['operation_id']:
            plan_revisions.append(claim['plan_revision'])
            if claim['binding_revision'] is not None:
                binding_revisions.append(claim['binding_revision'])
    proposed = {'plan_id': plan_id, 'plan_revision': max(plan_revisions) + 1,
        'binding_revision': max(binding_revisions) + 1 if current_binding else None,
        'requirements': {row['requirement_id']: row['requirement_id'] for row in selected['requirements']},
        'flows': {row['id']: row['id'] for row in selected['definitions']['flows']},
        'task_definitions': {str(key): snapshot.tasks[key] for key in sorted(task_ids)}}
    _owner.require(allocations is None or allocations == proposed, 'unchanged reviewed public allocation claim', proposed,
            _owner.codec.ReasonCode.INPUT_STALE)
    plan = _owner.deepcopy(selected)
    plan['revision'] = proposed['plan_revision']
    plan['lineage'] = {'previous_plan_ref': current_ref,
        'change_summary': 'Reviewed compensation ' + request['operation_id'] + ': ' + request['reason'],
        'identity_alignment': [{'kind': kind, 'previous_id': row['id'], 'current_id': row['id'],
            'rationale': 'Retained existing formal identity during reviewed compensation'}
            for kind, family in (('flow', 'flows'), ('command', 'commands'), ('state', 'states'))
            for row in current['definitions'][family]]}
    # Existing self references must track the new immutable owner revision.
    for child in _owner.records._walk(plan):
        if child.get('owner_plan_id') == plan_id and 'owner_revision' in child:
            child['owner_revision'] = plan['revision']
    return task_ids, all_plans, proposed, plan
