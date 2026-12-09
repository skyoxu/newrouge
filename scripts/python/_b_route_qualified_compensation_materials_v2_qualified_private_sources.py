"""Qualified private sources."""

from __future__ import annotations

def _read_current_qualified_private_sources(
    _owner, identity, value, states, qualified_leaf, retain, spend, resolve_private_file, root, context,
):
    _owner.need(value.get('schema_version') in (*_owner.SUBJECTS,_owner.LEGACY_COMPENSATION),
         'known explicit qualified/current or unchanged legacy history family')
    states[identity] = 'active'
    private_fields=('schema_version','producer','operation_id','request','preview','policy_identity',
        'original_operation','original_effects','current_files','task_definitions','native_threads','native_turns')
    if value['schema_version'] in _owner.SUBJECTS:private_fields+=('private_files',)
    _owner.shape(value,private_fields,'complete actual original private subject')
    raw_files, roles, uses, aliases, private_owners, private_source_leaves = {}, {}, {}, set(), {}, []
    for name, encoded in value['current_files'].items():
        _owner.codec.validate_reference_path(name)
        _owner.need(name.casefold() not in aliases and type(encoded) is str, 'unaliased original raw capture')
        aliases.add(name.casefold()); spend(len(encoded) + 16, 'base64')
        raw_files[name] = _owner.base64.b64decode(encoded, validate=True)
        roles[name], uses[name] = set(), []

    if value['schema_version'] in _owner.SUBJECTS:
        for name,meta in value['private_files'].items():
            _owner.codec.validate_reference_path(name)
            _owner.need(name.casefold() not in aliases,'disjoint unaliased inline/private captures',name)
            aliases.add(name.casefold())
            data,owner=resolve_private_file(root,name,meta,context=context)
            retain(owner)
            if meta['kind']=='qualified_capsule':
                leaf=qualified_leaf(owner.operation(),owner)
                if leaf not in private_source_leaves:private_source_leaves.append(leaf)
            raw_files[name]=data;roles[name],uses[name]=set(),[]
            private_owners[name]=(owner,meta)
            spend(128+len(name),'private_reference')
    return raw_files, roles, uses, private_owners, private_source_leaves
