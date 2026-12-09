"""Review private capture."""

from __future__ import annotations

def _private_meta(_owner, handle, kind, role, data, *, profile):
    return {'schema_version':profile.name('private-file'),'owner_operation_id':handle.operation()['operation_id'],
        'owner_subject_digest':handle.identity(),'owner_auth_digest':_owner.codec.canonical_digest(handle.binding()),
        'kind':kind,'role':role,'raw_digest':_owner.codec.raw_digest(data),'raw_bytes':len(data)}


def capture_files(_owner, snapshot, *, original, profile):
    """New subject only: complete inline semantics + exact private file refs.

    Old actual bytes are neither rewritten nor recursively base64 copied. This
    is not a compression witness: each referenced original is resolved through
    its real opaque owner again when consumed. Old v2 subjects remain unchanged.
    """
    _owner.history(snapshot.root,original,profile=profile)
    _owner.bind_action(snapshot)
    owners={}
    for handle in snapshot._qualified_history_handles:
        for name,data in handle.files().items():
            owners[name]=_owner._private_meta(handle,'review_support',handle.roles()[name],data,profile=profile)
        name=_owner.journal._operation_ref(handle.operation()['operation_id'])
        owners[name]=_owner._private_meta(handle,'original_operation','semantic:original_operation',handle.operation_raw(),profile=profile)
        if type(handle) in (*_owner.original_host.AUTHENTICATED_TYPES,_owner.published.PublishedHistoryVerification):
            ref=handle.operation()['frozen']['request']['material']['handoff_ref']
            if ref['path'] in snapshot.files:
                data=snapshot.read(ref['path'])
                _owner.need(_owner.codec.raw_digest(data)==ref['raw_digest'],'actual qualified private carrier')
                owners[ref['path']]=_owner._private_meta(handle,'qualified_capsule','host:qualified_origin_proof',data,profile=profile)
    inline,private={},{}
    for name,digest in list(snapshot.files.items()):
        if digest is None:continue
        if name in owners:
            _owner.need(owners[name]['raw_digest']==digest,'same actually observed owner private original',name)
            private[name]=owners[name]
        else:inline[name]=_owner.base64.b64encode(snapshot.read(name)).decode('ascii')
    return inline,private


def resolve_private_file(_owner, root, name, meta, *, context):
    if type(meta) is dict and meta.get('schema_version')==_owner.materials.PREFIX+'private-file.v1':
        return _owner.previous_owner.resolve_private_file(root,name,meta)
    _owner.review.shape(meta,('schema_version','owner_operation_id','owner_subject_digest','owner_auth_digest',
        'kind','role','raw_digest','raw_bytes'),'closed qualified private file reference')
    profile=_owner.profiles.select('private-file',meta['schema_version'])
    _owner.need(meta['schema_version']==profile.name('private-file') and type(meta['raw_bytes']) is int
         and meta['raw_bytes']>=0,'known qualified private reference version/type')
    _owner.codec.validate_reference_path(name)
    operation=_owner.journal.read_operation(root,operation_id=meta['owner_operation_id'])
    handle=_owner.history(root,operation,profile=profile,context=context)
    _owner.need(meta['owner_subject_digest']==handle.identity()
         and meta['owner_auth_digest']==_owner.codec.canonical_digest(handle.binding()),'actual opaque original owner binding')
    if meta['kind']=='review_support':
        files=handle.files();roles=handle.roles()
        _owner.need(name in files and meta['role']==roles[name],'actual owner-declared private support role',name)
        data=files[name]
    elif meta['kind']=='original_operation':
        _owner.need(name==_owner.journal._operation_ref(operation['operation_id']) and meta['role']=='semantic:original_operation',
             'actual original operation carrier')
        data=handle.operation_raw()
    elif meta['kind']=='qualified_capsule':
        _owner.need(type(handle) in (*_owner.original_host.AUTHENTICATED_TYPES,_owner.published.PublishedHistoryVerification),'actual original qualified capsule owner')
        ref=operation['frozen']['request']['material']['handoff_ref']
        _owner.need(name==ref['path'] and meta['raw_digest']==ref['raw_digest']
             and meta['role']=='host:qualified_origin_proof','exact original private capsule carrier')
        data=_owner.review.path(root,name).read_bytes()
    else:_owner.need(False,'known actual private carrier kind')
    _owner.need(_owner.codec.raw_digest(data)==meta['raw_digest'] and len(data)==meta['raw_bytes'],
         'complete exact original private bytes, never caller dictionary proof',name)
    return data,handle


def restore_captured_files(_owner, root, subject, *, context):
    """Audit-only lossless logical capture reconstruction, no writes/approval."""
    _owner.need(subject['schema_version'] in (_owner.SUBJECT,_owner.profiles.PUBLISHED.name('subject')),'explicit factored qualified subject only')
    result={name:_owner.base64.b64decode(value,validate=True) for name,value in subject['current_files'].items()}
    for name,meta in subject['private_files'].items():
        _owner.need(name not in result,'disjoint inline/private current capture')
        result[name]=_owner.resolve_private_file(root,name,meta,context=context)[0]
    return result
