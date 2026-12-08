"""Adoption task operation claims."""

from __future__ import annotations


def _validate_compilation_operation_claims(_owner, operation, frozen, records, resource_scopes, digest_validator):
    _owner.journal._operation_schema(frozen, 'Frozen')
    allocation = frozen['allocations']
    _owner.codec.validate_business_id(allocation['plan_id'])
    for field in ('plan_revision', 'binding_revision', 'origins_revision', 'next_taskmaster_id_base'):
        _owner.codec._positive_integer(allocation[field], _owner.codec.Stage.CONTENT)
    _owner.require(type(allocation['task_definitions']) is dict, 'joined Task definition claims', 'task_definitions')
    for task_id, digest in allocation['task_definitions'].items():
        _owner.require(type(task_id) is str and task_id.isascii() and task_id.isdecimal()
                and str(_owner.codec.validate_task_id(int(task_id))) == task_id,
                'canonical existing Task ID key', task_id, _owner.codec.ReasonCode.INVALID_TYPE)
        _owner.require(digest_validator.is_valid(digest), 'shared strict digest', task_id, _owner.codec.ReasonCode.INVALID_DIGEST)
    _owner.require(type(allocation['task_ids']) is dict, 'allocated Task ID map', 'task_ids', _owner.codec.ReasonCode.INVALID_TYPE)
    for ckey, claim in allocation['task_ids'].items():
        _owner.require(type(ckey) is str and bool(ckey) and type(claim) is dict,
                'valid allocated Task entry', ckey, _owner.codec.ReasonCode.INVALID_TYPE)
        _owner.codec.validate_task_id(claim['taskmaster_id'])
        _owner.codec.validate_business_id(claim['business_id'])
        _owner.require(claim.get('view') in {'back', 'gameplay'},
                'back or gameplay view', claim.get('view'), _owner.codec.ReasonCode.INVALID_ENUM)
    binding_count = 0
    origins_count = 0
    triplet_paths = set()
    expected_triplets = set(_owner.TRIPLET.values())
    for target in frozen['targets']:
        mode = target.get('verification_mode')
        path = target['path']
        if mode == 'immutable_bytes':
            payload = target['after_payload']
            checked = records.validate_record(payload, path=path)
            if not checked.ok:
                raise _owner.codec.CodecError(checked.diagnostic)
            _owner.require(payload['schema_version'] == target['schema_version'],
                    'known exact target schema', path)
            if payload['schema_version'] == _owner.BINDING:
                binding_count += 1
                _owner.require(payload['plan_id'] == allocation['plan_id']
                        and type(payload['binding_revision']) is int
                        and payload['binding_revision'] == allocation['binding_revision'],
                        'typed binding allocation reflected in target', operation['operation_id'])
            elif payload['schema_version'] == 'newrouge.b-route-origins.v1':
                origins_count += 1
                _owner.require(type(payload['revision']) is int
                        and payload['revision'] == allocation['origins_revision'],
                        'typed origins allocation reflected in target', operation['operation_id'])
            else:
                _owner.fail(_owner.codec.ReasonCode.SCHEMA_MISMATCH,
                     'binding or origins immutable target for task_compilation', payload['schema_version'],
                     operation_id=operation['operation_id'])
        elif mode == 'task_definition_projection':
            _owner.require(target.get('codec_version') == records.PROJECTION_CODEC,
                    records.PROJECTION_CODEC, target.get('codec_version'),
                    _owner.codec.ReasonCode.UNKNOWN_CODEC_VERSION)
            _owner.require(path in expected_triplets and path not in triplet_paths,
                    'unique Taskmaster triplet target path', path)
            triplet_paths.add(path)
        else:
            _owner.fail(_owner.codec.ReasonCode.INVALID_ENUM,
                 'immutable_bytes or task_definition_projection', mode,
                 operation_id=operation['operation_id'])
    _owner.require(binding_count == 1 and origins_count == 1 and triplet_paths == expected_triplets,
            'one binding, one origins, and all three triplet targets for task_compilation',
            operation['operation_id'])
    minimum = resource_scopes(
        target_paths=[row['path'] for row in frozen['targets']],
        plan_ids=[allocation['plan_id']],
        task_ids=[int(k) for k in allocation['task_definitions']],
    )
    _owner.require(set(minimum) <= set(frozen['scope_ids']), 'complete owned resource scope',
            operation['operation_id'], _owner.codec.ReasonCode.PENDING)
