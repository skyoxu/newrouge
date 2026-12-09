"""Compensation actual targets."""

from __future__ import annotations

def _derive_compensation_targets(
    _owner, original, snapshot, bundle, catalog, plan_id, selected_binding, task_ids, all_plans,
    proposed, plan,
):
    targets = []
    def target(payload):
        path = _owner.records._managed_path(payload)
        raw = _owner.projection.serialized(payload)
        checked = _owner.records.validate_record(raw, path=path)
        if not checked.ok:
            raise _owner.codec.CodecError(checked.diagnostic)
        before = snapshot.read(path, optional=True)
        _owner.require(before is None or payload['schema_version'] == 'newrouge.b-route-origins.v1',
                'fresh immutable revision path', path)
        targets.append({'path': path, 'schema_version': payload['schema_version'],
            'before_raw_digest': None if before is None else _owner.codec.raw_digest(before),
            'after_payload': payload, 'after_raw_digest': _owner.codec.raw_digest(raw), 'verification_mode': 'immutable_bytes'})
        return _owner.projection.reference(path, raw)
    new_plan_ref = target(plan)
    new_binding_ref = None
    if selected_binding is not None:
        new_plan_ref = _owner.adoption.adopted_plan_ref(targets[0])
        binding = _owner.deepcopy(selected_binding)
        binding['binding_revision'] = proposed['binding_revision']
        binding['plan_ref'] = new_plan_ref
        new_binding_ref = target(binding)
    origins = _owner.deepcopy(bundle.reference(catalog['origins_ref']))
    snapshot.read(catalog['origins_ref']['path'])
    if new_binding_ref is not None:
        origins['revision'] += 1
        for row in origins['tasks']:
            row['plan_refs'] = [new_plan_ref if ref['entity_id'] == plan_id else ref for ref in row['plan_refs']]
            row['binding_refs'] = [new_binding_ref if ref['entity_id'] == plan_id else ref for ref in row['binding_refs']]
        target(origins)
    from _b_route_operation_scope import resource_scopes
    definitions = [value['definitions'] for _, value in snapshot.committed if value['schema_version'] == _owner.adoption.PLAN]
    scope_ids = sorted(set(original['frozen']['scope_ids']) | set(bundle.selected_scopes) | set(resource_scopes(
        target_paths=[row['path'] for row in targets] + (list(_owner.adoption.TRIPLET.values()) if task_ids else []),
        plan_ids=all_plans,
        requirement_ids={row['requirement_id'] for _, value in snapshot.committed if value['schema_version'] == _owner.adoption.PLAN
                         for row in value['requirements']},
        flow_ids={row['id'] for defs in definitions for row in defs['flows']}, task_ids=task_ids,
        command_ids={row['id'] for defs in definitions for row in defs['commands']},
        state_ids={row['id'] for defs in definitions for row in defs['states']})))
    task_docs = {name: _owner.records.task_document_digest(name, snapshot.read(name))
                 for name in _owner.adoption.TRIPLET.values() if task_ids and snapshot.files.get(name) is not None}
    task_raw = {name: snapshot.files[name] for name in task_docs}
    return targets, scope_ids, task_docs, task_raw
