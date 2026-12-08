"""Qualified legacy projection."""

from __future__ import annotations

def _project_legacy_qualified_authority(
    _owner, value, identity, source_subjects, root, history, profile, context, qualified_leaf, retain,
    frames, bindings,
):
    fields={k:_owner.deepcopy(v) for k,v in value.items() if k!='current_files'}
    for index,row in enumerate(fields.get('authority_files',[])):
        ref=row['reference']
        data=_owner.base64.b64decode(row['raw_base64'],validate=True)
        try:cap=_owner.codec.strict_json_loads(data)
        except _owner.codec.CodecError:continue
        if type(cap) is not dict or not str(cap.get('schema_version','')).startswith('newrouge.b-route-qualified-origin-capsule.'):continue
        _owner.need(cap['schema_version']=='newrouge.b-route-qualified-origin-capsule.v1','known typed authority capsule version')
        _owner.need(ref['schema_version'] in ('newrouge.b-route-qualified-origin-capsule.v1','raw.bytes.v1')
             and row['text'].encode('utf-8')==data and _owner.codec.raw_digest(data)==ref['raw_digest'],
             'exact actual qualified authority carrier, independent of caller role labels')
        op=_owner.journal.read_operation(root,operation_id=cap['operation_id'])
        h=history(root,op,profile=profile,context=context)
        _owner.need(op['schema_version']=='newrouge.b-route-adoption-operation.v2'
             and ref['path']==op['frozen']['request']['material']['handoff_ref']['path']
             and ref['raw_digest']==op['frozen']['request']['material']['handoff_ref']['raw_digest']
             and cap==h._capsule,'actual original owner for typed qualified authority')
        leaf=qualified_leaf(op,h)
        if leaf not in source_subjects:source_subjects.append(leaf)
        key=retain(h)
        fields['authority_files'][index]={'schema_version':_owner.AUTHORITY_VIEW,'reference':ref,
            'carrier_schema':'newrouge.b-route-qualified-origin-capsule.v1',
            'carrier_raw_digest':_owner.codec.raw_digest(data),'semantic_frame_ref':leaf,
            'public_subject_digest':frames[leaf]['public_subject_digest'],
            'historical_auth_digest':_owner.codec.canonical_digest(bindings[key])}
    return {'schema_version':_owner.LEGACY_PUBLIC,'original_subject_schema':value['schema_version'],
        'operation_id':value['operation_id'],'private_subject_digest':identity,'fields':fields}
