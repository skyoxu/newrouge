"""Commit intent envelope."""

from __future__ import annotations


def _schema(_owner, value):
    import _b_route_fast_cache as fast_cache
    import _b_route_schema_resources as schemas
    # Live bytes on every call (no stat()-only key): the commit-intent schema plus
    # every resource the base plan validator consumes, keyed by exact raw digests.
    intent_raw = _owner.SCHEMA_PATH.read_bytes()
    base_contents = schemas.resources(None)
    skey = (
        str(_owner.SCHEMA_PATH), _owner.codec.raw_digest(intent_raw),
        str(schemas.DIRECTORY), tuple((name, _owner.codec.raw_digest(raw)) for name, raw in base_contents),
    )
    fast_cache._ensure_schema_deps()
    with _owner._COMMIT_CACHE_LOCK:
        validator = _owner._COMMIT_INTENT_VALIDATOR_CACHE.get(skey)
    if validator is None:
        document = _owner.codec.strict_json_loads(intent_raw)
        validator = schemas.validator('newrouge.b-route-plan.v1').evolve(schema=document)
        with _owner._COMMIT_CACHE_LOCK:
            if len(_owner._COMMIT_INTENT_VALIDATOR_CACHE) >= 8:
                _owner._COMMIT_INTENT_VALIDATOR_CACHE.clear()
            _owner._COMMIT_INTENT_VALIDATOR_CACHE[skey] = validator
    errors = sorted(validator.iter_errors(value), key=lambda item: str(list(item.path)))
    _owner._require(not errors, 'closed versioned commit intent', 'schema mismatch', _owner.codec.ReasonCode.SCHEMA_MISMATCH)


def _seal(_owner, value, *, _skip_schema):
    value = _owner.deepcopy(value)
    value['catalog_after_digest'] = _owner._digest(_owner._decode(value['catalog_after']))
    value['intent_digest'] = _owner.codec.canonical_digest({key: item for key, item in value.items() if key != 'intent_digest'})
    if not _skip_schema:
        _owner._schema(value)
    return value


def _is_task_compilation(_owner, envelope):
    return envelope['schema_version'] == _owner.journal.TASK_COMPILATION_SCHEMA


def _is_chapter4_binding(_owner, envelope):
    return envelope['schema_version'] == _owner.journal.CHAPTER4_BINDING_SCHEMA


def _is_stage5_obligations(_owner, envelope):
    return envelope['schema_version'] == _owner.journal.STAGE5_OBLIGATIONS_SCHEMA


def _is_policy_switch(_owner, envelope):
    return envelope['schema_version'] == _owner.journal.POLICY_SWITCH_SCHEMA


def _is_a_revocation(_owner, envelope):
    return envelope['schema_version'] == _owner.journal.A_REVOCATION_SCHEMA


def _has_projection_targets(_owner, envelope):
    return _owner._is_task_compilation(envelope) or (
        _owner._is_chapter4_binding(envelope)
        and any(row.get('verification_mode') == 'task_definition_projection' for row in envelope['frozen']['targets'])
    )
