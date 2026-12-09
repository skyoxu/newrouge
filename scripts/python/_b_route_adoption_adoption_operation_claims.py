"""Adoption adoption operation claims."""

from __future__ import annotations


def _validate_adoption_operation_claims(_owner, operation, frozen, records, resource_scopes):
    allocation = frozen['allocations']
    _owner.validate_allocations(allocation)
    definitions = {'commands': [], 'states': []}
    plan_count = 0
    for target in frozen['targets']:
        payload = target['after_payload']
        checked = records.validate_record(payload, path=target['path'])
        if not checked.ok:
            raise _owner.codec.CodecError(checked.diagnostic)
        _owner.require(payload['schema_version'] == target['schema_version'], 'known exact target schema', target['path'])
        if payload['schema_version'] == _owner.PLAN:
            plan_count += 1
            _owner.require(payload['plan_id'] == allocation['plan_id'] and
                    type(payload['revision']) is int and payload['revision'] == allocation['plan_revision'],
                    'typed plan allocation reflected in target', operation['operation_id'])
            _owner.require(_owner._ids(payload, 'requirements') == set(allocation['requirements'].values()) and
                    _owner._ids(payload, 'flows') == set(allocation['flows'].values()),
                    'complete allocated definition projection', operation['operation_id'])
            definitions = payload['definitions']
    _owner.require(plan_count == 1, 'one plan projection for an adoption operation', operation['operation_id'])
    _owner.validate_binding_targets(allocation, frozen['targets'])
    minimum = resource_scopes(target_paths=[row['path'] for row in frozen['targets']],
        plan_ids=[allocation['plan_id']],
        requirement_ids=set(allocation['requirements']) | set(allocation['requirements'].values()),
        flow_ids=allocation['flows'].values(), task_ids=[int(k) for k in allocation['task_definitions']],
        command_ids=[row['id'] for row in definitions['commands']],
        state_ids=[row['id'] for row in definitions['states']])
    _owner.require(set(minimum) <= set(frozen['scope_ids']), 'complete owned resource scope', operation['operation_id'],
            _owner.codec.ReasonCode.PENDING)
