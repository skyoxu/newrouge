"""Commit local intent checks."""

from __future__ import annotations


def validate_local(_owner, root, envelope, *, _readonly):
    """Validate optional local commit metadata without erasing operation history."""
    intent_ref, pending_ref = _owner._paths(envelope['operation_id'])
    raw = _owner._read(root, intent_ref, optional=True)
    pending = _owner._read(root, pending_ref, optional=True)
    cache_key = (envelope['operation_id'], envelope['frozen_digest'], _owner._digest(raw), _owner._digest(pending))
    with _owner._COMMIT_CACHE_LOCK:
        found = cache_key in _owner._VALIDATE_LOCAL_CACHE
        cached = _owner._VALIDATE_LOCAL_CACHE.get(cache_key)
    if found:
        if cached is None:
            return None
        # _readonly=True is reserved for verified read-only internal callers.
        return cached if _readonly else _owner.deepcopy(cached)
    expected_marker = {'schema_version': _owner.SCHEMA + '.pending', 'operation_id': envelope['operation_id'],
                       'frozen_digest': envelope['frozen_digest']}
    if pending is not None:
        _owner._require(_owner.codec.strict_json_loads(pending) == expected_marker, 'exact owned pending marker', pending_ref)
    if raw is None:
        with _owner._COMMIT_CACHE_LOCK:
            if len(_owner._VALIDATE_LOCAL_CACHE) >= 128:
                _owner._VALIDATE_LOCAL_CACHE.clear()
            _owner._VALIDATE_LOCAL_CACHE[cache_key] = None
        return None
    value = _owner.codec.strict_json_loads(raw)
    _owner._schema(value)
    _owner._require(value == _owner._seal(value, _skip_schema=True) and value['operation_id'] == envelope['operation_id']
             and value['frozen_digest'] == envelope['frozen_digest'], 'original operation-bound intent', intent_ref)
    frozen = envelope['frozen']
    _owner._require(value['receipt']['operation_digest'] == envelope['frozen_digest']
             and value['receipt']['operation_id'] == envelope['operation_id'], 'receipt bound to complete frozen request', intent_ref)
    target_names = {row['path'] for row in frozen['targets']}
    _owner._require(set(value['before_files']) == target_names | {_owner.records.CATALOG_PATH}, 'complete original before images', intent_ref)
    overrides = _owner._target_overrides(envelope, value['before_files']) if _owner._has_projection_targets(envelope) else None
    for target in frozen['targets']:
        if _owner._has_projection_targets(envelope) and target['verification_mode'] == 'task_definition_projection':
            continue
        _owner._require(_owner._digest(_owner._decode(value['before_files'][target['path']])) == target['before_raw_digest'],
                 'original target before bytes', target['path'])
    _owner._require(value['catalog_before'] == value['before_files'][_owner.records.CATALOG_PATH], 'same original catalog image', intent_ref)
    expected = _owner.projection.receipt_for_frozen(operation_id=envelope['operation_id'], frozen=frozen,
        resolved_definitions=value['receipt']['resolved_definitions'],
        catalog_before=_owner._decode(value['catalog_before']), target_overrides=overrides)
    _owner._require(expected == value['receipt'], 'exact original receipt draft', intent_ref)
    if value['catalog_after'] is not None:
        catalog_raw = _owner._decode(value['catalog_after'])
        checked = _owner.records.validate_record(catalog_raw, path=_owner.records.CATALOG_PATH)
        if not checked.ok:
            raise _owner.codec.CodecError(checked.diagnostic)
        catalog = _owner.codec.strict_json_loads(catalog_raw)
        old = _owner._decode(value['publication_base'])
        if old is None:
            revision = 1
        else:
            old_checked = _owner.records.validate_record(old, path=_owner.records.CATALOG_PATH)
            if not old_checked.ok:
                raise _owner.codec.CodecError(old_checked.diagnostic)
            old_rev = _owner.codec.strict_json_loads(old).get('revision')
            _owner._require(type(old_rev) is int and old_rev >= 1, 'positive integer publication base revision', intent_ref)
            revision = old_rev + 1
        _owner._require(catalog['revision'] == revision, 'one catalog revision per publication', intent_ref)
        heads = {row['scope_id']: row for row in catalog['scope_heads']}
        ref = _owner.projection.reference(_owner.records.BASE + 'commits/' + envelope['operation_id'] + '.json',
                                   _owner.projection.serialized(value['receipt']))
        _owner._require(all(key in heads and heads[key]['receipt_ref'] == ref for key in frozen['scope_ids']),
                 'all frozen scopes select one receipt', intent_ref)
    _owner._require(value['phase'] not in ('publishing', 'published', 'complete') or value['catalog_after'] is not None,
             'durable catalog payload before publication', intent_ref)
    stored = _owner.deepcopy(value)
    with _owner._COMMIT_CACHE_LOCK:
        if len(_owner._VALIDATE_LOCAL_CACHE) >= 128:
            _owner._VALIDATE_LOCAL_CACHE.clear()
        _owner._VALIDATE_LOCAL_CACHE[cache_key] = stored
    return value
