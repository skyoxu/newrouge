"""Adoption target projection."""

from __future__ import annotations


def validate_lineage(_owner, payload, alignment, allocations, prior):
    rows = payload['lineage']['identity_alignment']
    if prior is None:
        _owner.require(not rows, 'no historical correspondence for a new plan', rows)
        return
    old = {kind: {row['id'] for row in prior['definitions'][plural]}
           for kind, plural in (('flow', 'flows'), ('command', 'commands'), ('state', 'states'))}
    current = {kind: {row['id'] for row in payload['definitions'][plural]}
               for kind, plural in (('flow', 'flows'), ('command', 'commands'), ('state', 'states'))}
    previous_seen, current_seen = set(), set()
    flow_alignment = {allocations['flows'][row['candidate_id']]: row for row in alignment['flows']}
    for row in rows:
        kind, previous_id, current_id = row['kind'], row['previous_id'], row['current_id']
        _owner.require(kind in old and previous_id in old[kind] and current_id in current[kind],
                'real previous and projected current typed definition', row)
        _owner.require((kind, previous_id) not in previous_seen and (kind, current_id) not in current_seen,
                'one-to-one explicit lineage', row)
        previous_seen.add((kind, previous_id)); current_seen.add((kind, current_id))
        if kind == 'flow':
            mapping = flow_alignment[current_id]
            _owner.require(row['rationale'] == mapping['rationale'] and
                    (mapping['mode'] != 'reuse' or previous_id == mapping['stable_id']),
                    'same reviewed Flow correspondence and rationale', row)
        else:
            _owner.require(previous_id == current_id, 'stable command/state identity; no inferred rename', row)
    retained = {(kind, identity) for kind in old for identity in old[kind] & current[kind]}
    _owner.require(retained <= previous_seen & current_seen, 'complete retained-definition lineage', sorted(retained))
    for kind, identity in retained:
        _owner.require(any(row['kind'] == kind and row['previous_id'] == identity and row['current_id'] == identity
                    for row in rows), 'retained identity cannot be swapped in lineage', [kind, identity])


def adopted_plan_ref(_owner, target):
    payload = target['after_payload']
    return {'path': target['path'], 'schema_version': _owner.PLAN, 'entity_id': payload['plan_id'],
            'revision': payload['revision'], 'digest': _owner.codec.canonical_digest(payload),
            'verification_mode': 'canonical', 'codec_version': _owner.codec.CODEC_VERSION}


def validate_binding_targets(_owner, allocations, targets):
    plans = [row for row in targets if row['schema_version'] == _owner.PLAN]
    bindings = [row for row in targets if row['schema_version'] == _owner.BINDING]
    _owner.require(len(plans) == 1, 'one exact adopted plan projection', len(plans))
    _owner.require(len(bindings) == int(allocations['binding_revision'] is not None),
            'one complete binding target iff a binding revision is reserved', len(bindings))
    for row in bindings:
        binding = row['after_payload']
        _owner.require(binding['plan_id'] == allocations['plan_id'] and
                type(binding['binding_revision']) is int and binding['binding_revision'] == allocations['binding_revision']
                and _owner.codec.canonical_digest(binding['plan_ref']) == _owner.codec.canonical_digest(_owner.adopted_plan_ref(plans[0])),
                'exact same-batch canonical plan reference and independent binding identity', row['path'])


def _render(_owner, value, allocations, plan_ref):
    scalars = {k: allocations[k] for k in ('plan_id', 'plan_revision', 'binding_revision')}
    scalars.update({'requirement:' + k: v for k, v in allocations['requirements'].items()})
    scalars.update({'flow:' + k: v for k, v in allocations['flows'].items()})
    if type(value) is dict and set(value) == {'$allocation'}:
        _owner.require(value['$allocation'] in scalars and scalars[value['$allocation']] is not None,
                'known frozen allocation placeholder', value)
        return scalars[value['$allocation']]
    if type(value) is dict and set(value) == {'$adopted_plan_ref'}:
        _owner.require(value['$adopted_plan_ref'] is True and plan_ref is not None,
                'host-derived same-batch plan reference', value)
        return _owner.deepcopy(plan_ref)
    if type(value) is dict:
        return {k: _owner._render(v, allocations, plan_ref) for k, v in value.items()}
    if type(value) is list:
        return [_owner._render(v, allocations, plan_ref) for v in value]
    return _owner.deepcopy(value)


def _target_path(_owner, template, allocations):
    """Only literal text and the original three simple allocation fields."""
    allowed = {'plan_id', 'plan_revision', 'binding_revision'}
    _owner.require(type(template) is str, 'target path template string', type(template).__name__,
            _owner.codec.ReasonCode.INVALID_REFERENCE)
    try:
        # Parse before formatting: reject attribute/index access, conversions and
        # format widths before they can raise or allocate attacker-sized output.
        for _literal, field, specification, conversion in _owner.string.Formatter().parse(template):
            _owner.require(field is None or (field in allowed and allocations[field] is not None
                    and not specification and conversion is None),
                    'simple known allocation field', field, _owner.codec.ReasonCode.INVALID_REFERENCE)
        return template.format_map({key: allocations[key] for key in allowed})
    except (KeyError, ValueError, TypeError):
        _owner.fail(_owner.codec.ReasonCode.INVALID_REFERENCE, 'known target path allocation', template)
