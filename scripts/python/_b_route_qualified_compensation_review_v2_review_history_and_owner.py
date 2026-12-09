"""Review history and owner."""

from __future__ import annotations

def captured_source(_owner, root, subject, name, context):
    if type(context) in (_owner.previous_owner._SavedInputs,_owner.previous_owner.LegacyHistory):
        return _owner.previous_owner.captured_source(root,subject,name,context)
    encoded=subject['current_files'].get(name)
    if encoded is None and subject.get('schema_version') in (_owner.SUBJECT,_owner.profiles.PUBLISHED.name('subject')):
        _owner.need(name in subject['private_files'],'complete actual private carrier reference',name)
        data=_owner.resolve_private_file(root,name,subject['private_files'][name],context=context)[0]
    else:
        _owner.need(type(encoded) is str,'complete private captured semantic source',name)
        data=_owner.base64.b64decode(encoded,validate=True)
    if context is None:
        actual=_owner.review.path(root,name).read_bytes()
        _owner.need(actual==data,'actual current source byte capture',name)
    else:
        _owner.need((type(context) is _owner._SavedInputs and _owner.Path(root).absolute()==context.root
              and _owner.same(context.subject,subject))
             or (type(context) is _owner.LegacyHistory and _owner.Path(root).absolute()==context._root
                 and _owner.same(context._subject,subject)), 'actual same-read saved original owner frame scope')
        # The complete private subject and this exact captured raw map are bound
        # by the actual saved original schema/request/output/runtime. Do not
        # re-admit old current Task/catalog/source bytes against today's target.
    return data


def history(_owner, root, original, *, profile, context):
    root=_owner.Path(root).absolute()
    actual=_owner.journal.read_operation(root,operation_id=original['operation_id'])
    _owner.need(_owner.same(actual,original),'actual complete mixed-journal original operation')
    key=(str(root),original['operation_id'],_owner.codec.canonical_digest(original),profile.name('subject'),
         _owner.codec.canonical_digest(context.subject) if context is not None else None)
    with _owner.action() as graph:
        _owner.need(key not in graph['active'],'acyclic genuine original review history')
        if key in graph['histories']:
            value=graph['histories'][key];value.recheck();return value
        graph['active'].add(key)
        try:
            if original['schema_version']=='newrouge.b-route-adoption-operation.v2':
                _owner.need(_owner.selected(original),'exact qualified original adoption family')
                value=(_owner.published.verify(root,original['operation_id'],context=context) if profile is _owner.profiles.PUBLISHED
                       else _owner.original_host.authenticate(root,original['operation_id']))
                value.checked_original(root,original)
            elif _owner.selected(original):
                inputs,derived=_owner._verify_saved(root,original['frozen']['request'])
                expected=_owner.deepcopy(inputs.subject['preview']);expected['request']=original['frozen']['request']
                expected['authority_refs']=sorted([*expected['authority_refs'],*inputs.refs],key=lambda r:r['path'])
                _owner.need(_owner.codec.canonical_digest(expected)==original['frozen_digest'],'exact new qualified original frozen/effects')
                value=_owner.SavedHistory(_owner._MINT,root,_owner.deepcopy(original),
                    _owner.review.path(root,_owner.journal._operation_ref(original['operation_id'])).read_bytes(),inputs,derived)
            elif _owner.previous_owner.selected(original):
                value=_owner.previous_owner.history(root,original)
            else:
                value=_owner._legacy_history(root,original)
            graph['histories'][key]=value
            return value
        finally:graph['active'].remove(key)


def original_review(_owner, snapshot, original, *, profile):
    handle=_owner.history(snapshot.root,original,profile=profile)
    # These are actual verified raw supports, not caller roles or dictionaries.
    for name,data in handle.files().items():_owner.need(snapshot.read(name)==data,'original exact historical support',name)
    _owner.need(snapshot.read(_owner.journal._operation_ref(original['operation_id']))==handle.operation_raw(),
         'same observed original operation raw')
    bound=getattr(snapshot,'_qualified_history_handles',None)
    _owner.need(type(bound) is list,'current owner Snapshot historical boundary')
    if all(h.identity()!=handle.identity() for h in bound):bound.append(handle)
    snapshot.qualified_family=True
    subject=handle.subject();threads=set(subject['native_threads'])
    binding=handle.binding();evidence=binding.get('original_runtime',{})
    if type(evidence.get('thread_id')) is str:threads.add(evidence['thread_id'])
    turns=set(subject['native_turns'])
    if type(evidence.get('turn_id')) is str:turns.add(evidence['turn_id'])
    for node in evidence.get('nodes',[]):threads.add(node['thread_id']);turns.add(node['turn_id'])
    for seg in evidence.get('segments',[]):threads.add(seg['thread_id']);turns.add(seg['turn_id'])
    return sorted(threads),sorted(turns)
