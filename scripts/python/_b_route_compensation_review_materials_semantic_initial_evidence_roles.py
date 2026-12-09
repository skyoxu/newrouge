"""Semantic initial evidence roles."""

from __future__ import annotations

def _assign_original_formal_evidence_roles(_owner, raw, role, identity, original, operation_path, value):
    formal = {}
    for name, data in raw.items():
        if not data.lstrip().startswith(b'{'):
            continue
        try:
            document = _owner.codec.strict_json_loads(data)
        except _owner.codec.CodecError:
            continue
        if type(document) is dict and document.get('schema_version') in _owner.codec.SCHEMA_IDENTITY_REGISTRY:
            checked = _owner.records.validate_record(data, path=name)
            if not checked.ok:
                raise _owner.codec.CodecError(checked.diagnostic)
            formal[name] = document
            role(name, 'semantic:formal_record', owner=document['schema_version'])
    _owner.require(_owner.records.CATALOG_PATH in formal, 'actual catalog root in complete subject', identity)
    bundle = _owner.records._Bundle(raw, None, _owner.records.CATALOG_PATH, None, None)
    bundle.load(_owner.records.CATALOG_PATH)
    bundle.expand()
    for name in bundle.records:
        role(name, 'semantic:catalog_graph', owner='records.TypedReference', ref=_owner.records.CATALOG_PATH)
    for target in original['frozen']['targets']:
        name = target['path']
        if name in raw:
            _owner.require(_owner.codec.raw_digest(raw[name]) in (target['before_raw_digest'], target['after_raw_digest'])
                    or name in formal, 'known original target image or validated later formal revision', name)
            role(name, 'semantic:original_target', owner=original['schema_version'], ref=operation_path)
    if value['preview']['allocations']['task_definitions'] or any(name in raw for name in _owner.TASKS):
        _owner.require(all(name in raw for name in _owner.TASKS), 'complete current Task join triplet', identity)
        join = _owner.records.TaskJoinContext(*(_owner.codec.strict_json_loads(raw[name]) for name in _owner.TASKS))
        master, _ = join.indexes()
        _owner.require(all(int(key) in master for key in value['preview']['allocations']['task_definitions']),
                'actual affected Task identities', identity)
        for name in _owner.TASKS:
            role(name, 'semantic:task_join', owner='records.TaskJoinContext')
    return formal
