"""Commit catalog frames."""

from __future__ import annotations


def _catalog_frame(_owner, root, envelope, raw, before_files, *, origins_raw):
    if raw is None:
        return None
    from _b_route_operation_scope import resource_scopes
    catalog = _owner.codec.strict_json_loads(raw)
    checked = _owner.records.validate_record(raw, path=_owner.records.CATALOG_PATH)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    scopes = set(envelope['frozen']['scope_ids'])
    ids = {ref['entity_id'] for head in catalog['scope_heads'] for family in ('plan_refs', 'binding_refs')
           for ref in head[family] if set(resource_scopes(plan_ids=[ref['entity_id']])) & scopes}
    if not _owner._is_policy_switch(envelope) and not _owner._is_a_revocation(envelope):
        ids.add(envelope['frozen']['allocations']['plan_id'])
    tasks = {int(key) for key in envelope['frozen']['allocations'].get('task_definitions', {})}
    rows = [row for row in catalog['task_index'] if row['task_id'] in tasks
            or ids & {ref['entity_id'] for ref in row['plan_refs']}]
    tasks.update(row['task_id'] for row in rows)
    origin_ref = catalog['origins_ref']
    supplied_origin = origins_raw is not None
    if origins_raw is None:
        origins_raw = _owner._read(root, origin_ref['path'])
    # Our own unpublished governance replacement is interpreted against its
    # retained exact before image; no foreign edit receives this exception.
    if not supplied_origin and origin_ref['path'] in before_files:
        original = _owner._decode(before_files[origin_ref['path']])
        if original is not None:
            original_digest = (_owner.codec.raw_digest(original) if origin_ref['verification_mode'] == 'raw'
                               else _owner.codec.canonical_digest(_owner.codec.strict_json_loads(original)))
            if original_digest == origin_ref['digest']:
                origins_raw = original
    origins = _owner.codec.strict_json_loads(origins_raw)
    identity = _owner.codec.TypedReference.from_value(origin_ref)
    checked = _owner.records.validate_record(origins_raw, path=origin_ref['path'])
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    _owner._require(_owner.codec._record_identity(origins) == (identity.schema_version, identity.entity_id, identity.revision),
             'exact original origins identity', origin_ref['path'])
    expected_digest = _owner.codec.raw_digest(origins_raw) if origin_ref['verification_mode'] == 'raw' else _owner.codec.canonical_digest(origins)
    _owner._require(expected_digest == origin_ref['digest'], 'exact current origins reference', origin_ref['path'])
    return {'policy_ref': catalog['policy_ref'],
        'heads': [head for head in catalog['scope_heads'] if head['scope_id'] in scopes or any(
            ref['entity_id'] in ids for family in ('plan_refs', 'binding_refs') for ref in head[family])],
        'owners': [row for row in catalog['definition_owners'] if row['plan_ref']['entity_id'] in ids],
        'tasks': rows, 'origins': [row for row in origins['tasks'] if row['task_id'] in tasks]}


def _owned_paths(_owner, root, envelope):
    return {str(root / name) for name in [_owner.records.CATALOG_PATH, _owner._receipt_path(envelope),
        *_owner._paths(envelope['operation_id']), *(row['path'] for row in envelope['frozen']['targets'])]}
