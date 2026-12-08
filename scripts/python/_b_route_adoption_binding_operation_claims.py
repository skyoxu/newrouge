"""Adoption binding operation claims."""

from __future__ import annotations


def _validate_chapter4_operation_claims(_owner, operation, frozen, records, resource_scopes, digest_validator):
    _owner.journal._operation_schema(frozen, 'Frozen')
    allocation = frozen['allocations']
    _owner.codec.validate_business_id(allocation['plan_id'])
    for field in ('plan_revision', 'binding_revision', 'origins_revision'):
        _owner.codec._positive_integer(allocation[field], _owner.codec.Stage.CONTENT)
    _owner.require(type(allocation['task_definitions']) is dict, 'joined Task definition claims', 'task_definitions')
    for task_id, digest in allocation['task_definitions'].items():
        _owner.require(type(task_id) is str and task_id.isascii() and task_id.isdecimal()
                and str(_owner.codec.validate_task_id(int(task_id))) == task_id,
                'canonical existing Task ID key', task_id, _owner.codec.ReasonCode.INVALID_TYPE)
        _owner.require(digest_validator.is_valid(digest), 'shared strict digest', task_id, _owner.codec.ReasonCode.INVALID_DIGEST)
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
                        and payload['binding_revision'] == allocation['binding_revision']
                        and payload.get('stage') == '4',
                        'typed stage=4 binding allocation reflected in target', operation['operation_id'])
            elif payload['schema_version'] == 'newrouge.b-route-origins.v1':
                origins_count += 1
                _owner.require(type(payload['revision']) is int
                        and payload['revision'] == allocation['origins_revision'],
                        'typed origins allocation reflected in target', operation['operation_id'])
            else:
                _owner.fail(_owner.codec.ReasonCode.SCHEMA_MISMATCH,
                     'binding or origins immutable target for chapter4_binding', payload['schema_version'],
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
    _owner.require(binding_count == 1 and origins_count == 1 and triplet_paths in (set(), expected_triplets),
            'one stage=4 binding, one origins, and zero or three triplet targets for chapter4_binding',
            operation['operation_id'])
    public_sync_paths = [
        entry['path']
        for entry in frozen['refinement'].get('public_sync_entries', [])
    ]
    minimum = resource_scopes(
        target_paths=[row['path'] for row in frozen['targets']] + public_sync_paths,
        plan_ids=[allocation['plan_id']],
        task_ids=[int(k) for k in allocation['task_definitions']],
    )
    _owner.require(set(minimum) <= set(frozen['scope_ids']), 'complete owned resource scope',
            operation['operation_id'], _owner.codec.ReasonCode.PENDING)


def _validate_stage5_operation_claims(_owner, operation, frozen, records, resource_scopes, digest_validator):
    _owner.journal._operation_schema(frozen, 'Frozen')
    allocation = frozen['allocations']
    _owner.codec.validate_business_id(allocation['plan_id'])
    for field in ('plan_revision', 'binding_revision', 'origins_revision'):
        _owner.codec._positive_integer(allocation[field], _owner.codec.Stage.CONTENT)
    _owner.require(type(allocation['task_definitions']) is dict, 'joined Task definition claims', 'task_definitions')
    for task_id, digest in allocation['task_definitions'].items():
        _owner.require(type(task_id) is str and task_id.isascii() and task_id.isdecimal()
                and str(_owner.codec.validate_task_id(int(task_id))) == task_id,
                'canonical existing Task ID key', task_id, _owner.codec.ReasonCode.INVALID_TYPE)
        _owner.require(digest_validator.is_valid(digest), 'shared strict digest', task_id, _owner.codec.ReasonCode.INVALID_DIGEST)
    binding_count = 0
    origins_count = 0
    for target in frozen['targets']:
        mode = target.get('verification_mode')
        path = target['path']
        _owner.require(mode == 'immutable_bytes', 'immutable_bytes for stage5_obligations', mode,
                _owner.codec.ReasonCode.INVALID_ENUM)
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
                    and payload['binding_revision'] == allocation['binding_revision']
                    and payload.get('stage') == '5',
                    'typed stage=5 binding allocation reflected in target', operation['operation_id'])
        elif payload['schema_version'] == 'newrouge.b-route-origins.v1':
            origins_count += 1
            _owner.require(type(payload['revision']) is int
                    and payload['revision'] == allocation['origins_revision'],
                    'typed origins allocation reflected in target', operation['operation_id'])
        else:
            _owner.fail(_owner.codec.ReasonCode.SCHEMA_MISMATCH,
                 'binding or origins immutable target for stage5_obligations', payload['schema_version'],
                 operation_id=operation['operation_id'])
    _owner.require(binding_count == 1 and origins_count == 1,
            'one stage=5 binding and one origins target for stage5_obligations',
            operation['operation_id'])
    public_sync_paths = [
        entry['path']
        for entry in frozen['binding_meta'].get('public_sync_entries', [])
    ]
    minimum = resource_scopes(
        target_paths=[row['path'] for row in frozen['targets']] + public_sync_paths,
        plan_ids=[allocation['plan_id']],
        task_ids=[int(k) for k in allocation['task_definitions']],
    )
    _owner.require(set(minimum) <= set(frozen['scope_ids']), 'complete owned resource scope',
            operation['operation_id'], _owner.codec.ReasonCode.PENDING)
