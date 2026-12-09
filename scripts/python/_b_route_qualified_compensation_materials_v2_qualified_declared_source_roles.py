"""Qualified declared source roles."""

from __future__ import annotations

def _admit_declared_qualified_sources(
    _owner, value, qualified_leaf, raw_files, private_owners, root, context, role, saved, previous,
    operation_path, frame, mapping, private_support, formal, history, profile, frame_context, carriers,
    semantic_mappings, bodies, LegacyHistory,
):
    def read(name):
        _owner.need(name in raw_files,'complete declared source bytes',name)
        return raw_files[name]
    def contracts():
        return {name:data for name,data in raw_files.items()
            if name.startswith('Game.Core/Contracts/') and name.endswith('.cs')}
    for source_record, record in formal.items():
        for locator in _owner.records._walk(record):
            if set(locator) != {'owner','ref','files'}: continue
            _owner.need(locator['owner'] in _owner.OWNERS,'registered source owner')
            resolved = _owner.resolve_owned_ref(locator,read_bytes=read,contract_sources=contracts)
            for name in resolved:
                witness = (name,_owner.codec.raw_digest(raw_files[name]))
                cap = None
                try: candidate = _owner.codec.strict_json_loads(raw_files[name])
                except _owner.codec.CodecError: candidate = None
                if type(candidate) is dict and str(candidate.get('schema_version','')).startswith('newrouge.b-route-qualified-origin-capsule.'):
                    _owner.need(candidate['schema_version']=='newrouge.b-route-qualified-origin-capsule.v1',
                         'known source capsule version; no qualified/private fallback')
                    # Read exact actual operation, not caller capsule metadata.
                    cap_op = _owner.journal.read_operation(root,operation_id=candidate['operation_id'])
                    cap_handle = history(root,cap_op,profile=profile,context=context)
                    leaf = qualified_leaf(cap_op,cap_handle)
                    if leaf != previous and leaf not in frame['source_subjects']: frame['source_subjects'].append(leaf)
                    carriers[witness] = (cap_op,cap_handle,leaf)
                if witness in carriers:
                    cap_op, cap_handle, leaf = carriers[witness]
                    m = _owner.public.capsule_mapping(root,cap_op,cap_handle,locator,carrier_bytes=raw_files[name],
                        source_record=source_record,current_subject=value,frame_context=frame_context)
                    node = m.pop('document')
                    m['kind'] = 'qualified_native' if node is not None else 'qualified_opaque'
                    if name in mapping:
                        # Both exact original fragment uses share one carrier;
                        # complete native view wins over opaque proof use.
                        _owner.need(mapping[name]['carrier_raw_digest'] == m['carrier_raw_digest'], 'one actual carrier')
                        if mapping[name]['kind'] != 'qualified_native': mapping[name] = m
                    else: mapping[name] = m
                    if node is not None:
                        bodies[node['raw_digest']] = node
                        mapping[name]['public_document_digest'] = node['raw_digest']
                        semantic_mappings[witness]=_owner.deepcopy(mapping[name])
                    role(name,m['role'],owner=locator['owner'],ref=locator['ref'],source=source_record)
                    continue
                _owner.need(name not in private_owners or private_owners[name][1]['kind']!='original_operation'
                     or type(private_owners[name][0]) is LegacyHistory,
                     'unknown qualified operation semantic alias is not a private-source exemption',name)
                _owner.need(name!=operation_path or type(saved) is LegacyHistory,
                     'unknown whole-operation semantic alias cannot hide private qualified metadata',name)
                _owner.need(name not in private_support,'unapproved semantic use of private support cannot be hidden',name)
                role(name,'semantic:declared_source',owner=locator['owner'],ref=locator['ref'],source=source_record)
                if locator['owner'] == 'source_manifest':
                    manifest = _owner.codec.strict_json_loads(raw_files[name])
                    for row in manifest.get('sources',[]):
                        expected = row['sha256']; expected = expected if expected.startswith('sha256:') else 'sha256:'+expected
                        _owner.need(_owner.codec.raw_digest(read(row['path'])) == expected,'complete manifest source original bytes')
                        role(row['path'],'semantic:manifest_source',owner='source_manifest',ref=name,source=source_record)
