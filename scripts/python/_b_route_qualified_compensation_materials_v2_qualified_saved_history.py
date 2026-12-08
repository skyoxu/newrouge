"""Qualified saved history."""

from __future__ import annotations

def _admit_qualified_saved_history(
    _owner, identity, value, frames, verified, retain, legacy_projection, FRAME, bindings, raw_files,
    private_owners, private_source_leaves, root, context, role, history, visit, operation_mappings,
    profile,
):
    for name,(owner,meta) in private_owners.items():
        tag=meta['role'] if meta['kind']!='original_operation' else 'host:operation_metadata'
        role(name,tag,owner=owner.operation()['schema_version'],
             ref=owner.operation()['frozen']['request']['host_review_ref']['path'],source=name)

    original = value['original_operation']
    _owner.need(_owner.ordered(value['original_effects']) == _owner.ordered(original['frozen']['targets'])
         and value['request']['compensates']['operation_id'] == original['operation_id'],
         'complete exact original effects/relation')
    saved = history(root, original,profile=profile,context=context)
    key = retain(saved)
    before = saved.subject()
    previous = visit(before,saved,saved.saved_inputs() if hasattr(saved,'saved_inputs') else None)
    for name, data in saved.files().items():
        _owner.need(name in raw_files and raw_files[name] == data, 'actual original verified support bytes', name)
        role(name, saved.roles()[name], owner=original['schema_version'],
             ref=original['frozen']['request']['host_review_ref']['path'], source=name)
    operation_path = _owner.journal._operation_ref(original['operation_id'])
    _owner.need(operation_path in raw_files and raw_files[operation_path] == saved.operation_raw(),
         'actual complete original operation raw bytes')
    operation_view = _owner.public.operation_view(root,original,saved) if before['schema_version'] in _owner.ADOPTION_SUBJECTS else saved.operation_view()
    role(operation_path,'semantic:original_operation',owner=original['schema_version'],
         ref=operation_path,source=operation_path)
    sources=[leaf for leaf in private_source_leaves if leaf!=previous]
    if value['schema_version'] in _owner.SUBJECTS:
        fields={k:_owner.deepcopy(v) for k,v in value.items() if k not in ('current_files','private_files','native_threads','native_turns')}
        fields['original_operation']=_owner.deepcopy(operation_view)
    else:
        _owner.need(verified is not None,'actual unchanged legacy compensation owner')
        fields=legacy_projection(value,identity,sources)
        fields['fields']['original_operation']=_owner.deepcopy(operation_view)
    frame = {'schema_version':FRAME,'subject_digest':identity,'operation_id':value['operation_id'],
        'subject_schema':value['schema_version'],'semantic_fields':fields,'operation_view':None,
        'public_subject_digest':_owner.codec.canonical_digest(fields),'historical_auth_digest':
            _owner.codec.canonical_digest(verified.binding()) if verified is not None else None,
        'previous_subject':previous,'source_subjects':sources,'files':[]}
    frames[identity] = frame
    mapping = {operation_path:{'kind':'qualified_operation','historical_subject_digest':previous,
        'historical_auth_digest':_owner.codec.canonical_digest(bindings[key]),
        'carrier_raw_digest':_owner.codec.raw_digest(raw_files[operation_path]),
        'public_document_digest':_owner.codec.raw_digest(_owner.raw(operation_view))}}
    operation_mappings[(operation_path,_owner.codec.raw_digest(raw_files[operation_path]))]=(_owner.deepcopy(mapping[operation_path]),operation_view)
    return original, saved, previous, operation_path, operation_view, frame, mapping
