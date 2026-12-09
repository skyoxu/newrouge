"""Semantic original owner verification."""

from __future__ import annotations

def _verify_original_owner_materials(_owner, value, frame, raw, verify_review, role, visit):
    original = value['original_operation']
    _owner.require(value['original_effects'] == original['frozen']['targets']
            and value['request']['compensates']['operation_id'] == original['operation_id'],
            'exact original effects and operation relation', value['operation_id'])
    saved = verify_review(original)
    _owner.shape(saved, ('subject', 'files', 'roles'), 'original owner result')
    _owner.require(set(saved['files']) == set(saved['roles']), 'complete original owner support roles', original['operation_id'])
    for name, data in saved['files'].items():
        _owner.require(name in raw and raw[name] == data, 'exact original owner-verified support bytes', name)
        role(name, saved['roles'][name], owner=original['schema_version'],
             ref=original['frozen']['request']['host_review_ref']['path'], source=name)
    frame['previous_subject'] = visit(saved['subject'])
    operation_path = _owner.journal._operation_ref(original['operation_id'])
    _owner.require(operation_path in raw and _owner.codec.strict_json_loads(raw[operation_path]) == original,
            'complete original raw operation', operation_path)
    role(operation_path, 'semantic:original_operation', owner=original['schema_version'])
    return original, operation_path
