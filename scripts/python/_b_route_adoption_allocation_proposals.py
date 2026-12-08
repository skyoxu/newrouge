"""Adoption allocation proposals."""

from __future__ import annotations

import _b_route_adoption_adoption_definition_allocations as _adoption_definition_allocations


def _ids(_owner, content, kind):
    rows = content['requirements'] if kind == 'requirements' else content['definitions']['flows']
    key = 'requirement_id' if kind == 'requirements' else 'id'
    return {row[key] for row in rows}


def _current_plan_refs(_owner, snapshot):
    heads = (snapshot.catalog or {}).get('scope_heads', [])
    result = {ref['path'] for head in heads for ref in head['plan_refs']}
    records = dict(snapshot.committed)
    for head in heads:
        for ref in head['binding_refs']:
            binding = records.get(ref['path'])
            _owner.require(type(binding) is dict and binding.get('schema_version') == _owner.BINDING,
                    'verified current binding record', ref['path'], _owner.codec.ReasonCode.INPUT_STALE)
            # Binding revisions are independent from the referenced plan revision.
            result.add(binding['plan_ref']['path'])
    return result


def new_identity(_owner, prefix):
    return prefix + _owner.uuid.uuid4().hex


def propose_allocations(_owner, snapshot, alignment, operations, existing):
    """Propose opaque values; only the checked persistence callback assigns them."""
    _owner._shape(alignment, ('plan', 'binding', 'requirements', 'flows', 'tasks'), 'identity_alignment')
    old_claims = [row['frozen']['allocations'] for row in operations
                  if existing is None or row['operation_id'] != existing['operation_id']]
    plan = alignment['plan']
    _owner.require(type(plan) is dict and plan.get('mode') in {'new', 'reuse'}, 'plan alignment', plan)
    if plan['mode'] == 'new':
        _owner._shape(plan, ('mode',), 'plan')
        plan_id = existing['frozen']['allocations']['plan_id'] if existing else _owner.new_identity('PLAN-')
        _owner.require(not any(v.get('plan_id') == plan_id for _, v in snapshot.committed) and
                not any(v.get('plan_id') == plan_id for v in old_claims), 'unused new plan ID', plan_id,
                _owner.codec.ReasonCode.CONFLICT)
    else:
        _owner._shape(plan, ('mode', 'plan_ref'), 'plan')
        prior = snapshot.ref(plan['plan_ref'])
        _owner.require(isinstance(prior, dict) and prior.get('schema_version') == _owner.PLAN and plan['plan_ref']['path'] in _owner._current_plan_refs(snapshot),
                'currently published plan lineage', plan['plan_ref']['path'], _owner.codec.ReasonCode.UNPUBLISHED)
        _owner.require(plan['plan_ref']['path'] in snapshot.prepared['inputs']['dependencies']['files'],
                'prior plan in independently reviewed prepared input', plan['plan_ref']['path'])
        plan_id = prior['plan_id']
    _owner.codec.validate_business_id(plan_id)
    maximum = max([0] + [v['revision'] for _, v in snapshot.committed
        if v.get('schema_version') == _owner.PLAN and v['plan_id'] == plan_id] +
        [v['plan_revision'] for v in old_claims if v.get('plan_id') == plan_id])
    result = {'plan_id': plan_id, 'plan_revision': maximum + 1, 'binding_revision': None,
              'requirements': {}, 'flows': {}, 'task_definitions': {}}
    _adoption_definition_allocations._allocate_adoption_definition_ids(_owner, snapshot, alignment, existing, old_claims, plan_id, result)
    _adoption_definition_allocations._allocate_adoption_binding_revision(_owner, snapshot, alignment, old_claims, plan_id, result)
    _owner.require(type(alignment['tasks']) is list, 'explicit existing Task join list', alignment['tasks'])
    for row in alignment['tasks']:
        _owner._shape(row, ('task_id',), 'task alignment')
        task_id = _owner.codec.validate_task_id(row['task_id'])
        _owner.require(task_id in snapshot.tasks, 'existing joined Task ID', task_id)
        protected = {entry['task_id']: entry['definition_digest'] for entry in snapshot.protection['tasks']}
        _owner.require(protected.get(task_id) == snapshot.tasks[task_id],
                'unchanged protected relevant Task definition/history', task_id, _owner.codec.ReasonCode.INPUT_STALE)
        _owner.require(str(task_id) not in result['task_definitions'], 'unique Task mapping', task_id)
        result['task_definitions'][str(task_id)] = snapshot.tasks[task_id]
    if existing:
        _owner.require(_owner.codec.canonical_digest(result) == _owner.codec.canonical_digest(existing['frozen']['allocations']),
                'original frozen allocations and definitions', result,
                _owner.codec.ReasonCode.INPUT_STALE)
    return result
