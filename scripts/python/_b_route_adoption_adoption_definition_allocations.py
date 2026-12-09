"""Adoption adoption definition allocations."""

from __future__ import annotations


def _allocate_adoption_definition_ids(_owner, snapshot, alignment, existing, old_claims, plan_id, result):
    for kind, prefix in (('requirements', 'RQ-'), ('flows', 'FLOW-')):
        rows = alignment[kind]
        _owner.require(type(rows) is list and len({row.get('candidate_id') for row in rows if type(row) is dict}) == len(rows),
                'unique explicit identity correspondences', kind)
        _owner.require({row['candidate_id'] for row in rows} == _owner._ids(snapshot.handoff['proposal']['content'], kind),
                'complete candidate identity denominator', kind)
        for row in rows:
            candidate_id = _owner.codec.validate_business_id(row['candidate_id'])
            _owner.require(type(row.get('rationale')) is str and bool(row['rationale'].strip()), 'reviewed identity rationale', candidate_id)
            if row.get('mode') == 'allocate':
                _owner._shape(row, ('candidate_id', 'mode', 'rationale'), candidate_id)
                value = existing['frozen']['allocations'][kind][candidate_id] if existing else _owner.new_identity(prefix)
                occupied = [p['requirement_id'] for _, v in snapshot.committed if v['schema_version'] == _owner.PLAN for p in v['requirements']] if kind == 'requirements' else [p['id'] for _, v in snapshot.committed if v['schema_version'] == _owner.PLAN for p in v['definitions']['flows']]
                occupied += [x for claim in old_claims for x in claim.get(kind, {}).values()]
                _owner.require(value not in occupied, 'unused allocated definition ID', value, _owner.codec.ReasonCode.CONFLICT)
            else:
                _owner._shape(row, ('candidate_id', 'mode', 'rationale', 'stable_id', 'evidence_ref'), candidate_id)
                _owner.require(row['mode'] == 'reuse', 'allocate or explicit reuse', row['mode'])
                value = _owner.codec.validate_business_id(row['stable_id'])
                evidence = snapshot.ref(row['evidence_ref'])
                if isinstance(evidence, dict) and evidence.get('schema_version') == _owner.PLAN:
                    _owner.require(row['evidence_ref']['path'] in _owner._current_plan_refs(snapshot) and value in _owner._ids(evidence, kind),
                            'currently published aligned definition', value)
                    if kind == 'flows':
                        _owner.require(evidence['plan_id'] == plan_id,
                                'same Flow definition owner; external definitions remain references', value,
                                _owner.codec.ReasonCode.DUPLICATE_OWNER)
                else:
                    _owner.require(kind == 'requirements' and value == candidate_id and
                            row['evidence_ref']['path'] in snapshot.prepared['inputs']['dependencies']['files'],
                            'source-owned Requirement in verified prepared closure', value)
            result[kind][candidate_id] = value
        _owner.require(len(set(result[kind].values())) == len(result[kind]), 'one-to-one identity alignment', kind)


def _allocate_adoption_binding_revision(_owner, snapshot, alignment, old_claims, plan_id, result):
    binding = alignment['binding']
    _owner.require(type(binding) is dict and binding.get('mode') in {'none', 'new', 'revise'}, 'binding alignment', binding)
    if binding['mode'] == 'none':
        _owner._shape(binding, ('mode',), 'binding')
    else:
        if binding['mode'] == 'revise':
            _owner._shape(binding, ('mode', 'binding_ref'), 'binding')
            previous = snapshot.ref(binding['binding_ref'])
            _owner.require(isinstance(previous, dict) and previous.get('schema_version') == _owner.BINDING and previous['plan_ref']['entity_id'] == plan_id,
                    'binding lineage for same plan', binding)
            current_bindings = {ref['path'] for head in (snapshot.catalog or {}).get('scope_heads', [])
                                for ref in head['binding_refs']}
            _owner.require(binding['binding_ref']['path'] in current_bindings and
                    binding['binding_ref']['path'] in snapshot.prepared['inputs']['dependencies']['files'],
                    'current independently reviewed binding lineage', binding['binding_ref']['path'],
                    _owner.codec.ReasonCode.UNPUBLISHED)
        else:
            _owner._shape(binding, ('mode',), 'binding')
            _owner.require(not any(v['schema_version'] == _owner.BINDING and v['plan_ref']['entity_id'] == plan_id
                            for _, v in snapshot.committed),
                    'explicit lineage when revising an existing binding', plan_id)
        revisions = [v['binding_revision'] for _, v in snapshot.committed
                     if v['schema_version'] == _owner.BINDING and v['plan_ref']['entity_id'] == plan_id]
        revisions += [v['binding_revision'] for v in old_claims
                      if v.get('plan_id') == plan_id and v.get('binding_revision') is not None]
        result['binding_revision'] = max([0] + revisions) + 1
