"""Qualified formal record roles."""

from __future__ import annotations

def _assign_qualified_formal_record_roles(
    _owner, value, raw_files, private_owners, role, saved, original, operation_path, spend,
):
    private_support = set(saved.files()) | {name for name,(_,meta) in private_owners.items() if meta['kind']=='review_support'}
    formal = {}
    for name, data in raw_files.items():
        spend(16, 'formal_scan')
        if name in private_support or name==operation_path:continue
        if not data.lstrip().startswith(b'{'): continue
        try: value_json = _owner.codec.strict_json_loads(data)
        except _owner.codec.CodecError: continue
        if type(value_json) is dict and value_json.get('schema_version') in _owner.codec.SCHEMA_IDENTITY_REGISTRY:
            checked = _owner.records.validate_record(data,path=name)
            if not checked.ok: raise _owner.codec.CodecError(checked.diagnostic)
            formal[name] = value_json
            role(name,'semantic:formal_record',owner=value_json['schema_version'],ref=name,source=name)
    _owner.need(_owner.records.CATALOG_PATH in formal,'complete actual catalog root')
    bundle = _owner.records._Bundle(raw_files,None,_owner.records.CATALOG_PATH,None,None)
    bundle.load(_owner.records.CATALOG_PATH); bundle.expand()
    for name in bundle.records:
        role(name,'semantic:catalog_graph',owner='records.TypedReference',ref=_owner.records.CATALOG_PATH,source=name)
    for target in original['frozen']['targets']:
        name = target['path']
        if name in raw_files:
            _owner.need(_owner.codec.raw_digest(raw_files[name]) in (target['before_raw_digest'],target['after_raw_digest'])
                 or name in formal,'original target or validated later formal image',name)
            role(name,'semantic:original_target',owner=original['schema_version'],ref=operation_path,source=name)
    if value['preview']['allocations']['task_definitions'] or any(name in raw_files for name in _owner.TASKS):
        _owner.need(all(name in raw_files for name in _owner.TASKS),'complete current historical Task triplet')
        join = _owner.records.TaskJoinContext(*(_owner.codec.strict_json_loads(raw_files[name]) for name in _owner.TASKS))
        master,_ = join.indexes()
        _owner.need(all(int(k) in master for k in value['preview']['allocations']['task_definitions']),
             'actual complete Task domain')
        for name in _owner.TASKS:
            role(name,'semantic:task_join',owner='records.TaskJoinContext',ref=name,source=name)
    return private_support, formal
