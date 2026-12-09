"""Review legacy history."""

from __future__ import annotations

def _legacy_history(_owner, root, original):
    _owner.need(original['schema_version'] in ('newrouge.b-route-adoption-operation.v1',
        'newrouge.b-route-compensation-operation.v2'),'known original legacy operation family')
    ref=original['frozen']['request']['host_review_ref']
    _owner.need(ref['schema_version'] in (_owner.review.PROOF,_owner.review.COMPENSATION_PROOF),
         'legacy tickets retain original proof versions')
    saved=_owner.review.verified_historical_support(root,original)
    refs=[{'path':name,'schema_version':'raw.bytes.v1','raw_digest':_owner.codec.raw_digest(data)}
          for name,data in saved['files'].items()]
    # Preserve the actual typed proof ref; old proof raw is not a raw.bytes
    # alias for consumption, although every support byte remains exact.
    refs=[_owner.deepcopy(ref) if r['path']==ref['path'] else r for r in refs]
    return _owner.LegacyHistory(_owner._MINT,root,original,saved,refs)


def qualified_capture_hint(_owner, subject):
    # Only a route hint. Actual owner/capsule/source mapping is always rederived
    # before any new qualified proof may be sealed or consumed.
    for name,meta in subject.get('private_files',{}).items():
        if meta.get('kind')=='qualified_capsule':return True
    for name,encoded in subject['current_files'].items():
        if name.startswith(_owner.review.BASE+'/'):continue
        try:value=_owner.codec.strict_json_loads(_owner.base64.b64decode(encoded,validate=True))
        except (ValueError,_owner.codec.CodecError):continue
        if type(value) is dict and str(value.get('schema_version','')).startswith('newrouge.b-route-qualified-origin-capsule.'):
            _owner.need(value['schema_version']=='newrouge.b-route-qualified-origin-capsule.v1','known qualified capsule version; no fallback')
            return True
    return False


def family_for_snapshot(_owner, snapshot, *, profile):
    qualified_family=getattr(snapshot,'qualified_family',False)
    threads=set(snapshot.compensation_threads);turns=set(snapshot.compensation_turns)
    for name in list(snapshot.files):
        if snapshot.files[name] is None or name.startswith(_owner.review.BASE+'/') or not name.endswith('.json'):continue
        data=snapshot.read(name)
        try:value=_owner.codec.strict_json_loads(data)
        except _owner.codec.CodecError:continue
        if type(value) is not dict or not str(value.get('schema_version','')).startswith('newrouge.b-route-qualified-origin-capsule.'):continue
        _owner.need(value['schema_version']=='newrouge.b-route-qualified-origin-capsule.v1','known qualified capsule version; no legacy downgrade')
        op=_owner.journal.read_operation(snapshot.root,operation_id=value['operation_id'])
        h=_owner.history(snapshot.root,op,profile=profile)
        _owner.need(type(h) in (*_owner.original_host.AUTHENTICATED_TYPES,_owner.published.PublishedHistoryVerification) if profile is _owner.profiles.PUBLISHED else type(h) in _owner.original_host.AUTHENTICATED_TYPES,'actual qualified capsule original owner')
        cap_ref=op['frozen']['request']['material']['handoff_ref']
        _owner.need(_owner.codec.raw_digest(data)==cap_ref['raw_digest'] and value==h._capsule,
             'exact genuine captured qualified source carrier')
        original=h.subject();threads.update(original['native_threads']);turns.update(original['native_turns'])
        evidence=h.binding()['original_runtime']
        if type(evidence.get('thread_id')) is str:threads.add(evidence['thread_id'])
        if type(evidence.get('turn_id')) is str:turns.add(evidence['turn_id'])
        for node in evidence.get('nodes',[]):threads.add(node['thread_id']);turns.add(node['turn_id'])
        for seg in evidence.get('segments',[]):threads.add(seg['thread_id']);turns.add(seg['turn_id'])
        qualified_family=True
    snapshot.compensation_threads=sorted(threads);snapshot.compensation_turns=sorted(turns)
    snapshot.qualified_family=qualified_family
    _owner.bind_action(snapshot)
    return qualified_family


def consider_legacy_authorities(_owner, snapshot, subject, *, profile):
    for row in subject.get('authority_files',[]):
        ref=row['reference']
        data=_owner.base64.b64decode(row['raw_base64'],validate=True)
        try:cap=_owner.codec.strict_json_loads(data)
        except _owner.codec.CodecError:continue
        if type(cap) is not dict or not str(cap.get('schema_version','')).startswith('newrouge.b-route-qualified-origin-capsule.'):continue
        _owner.need(cap['schema_version']=='newrouge.b-route-qualified-origin-capsule.v1','known typed authority capsule version')
        _owner.need(ref['schema_version'] in ('newrouge.b-route-qualified-origin-capsule.v1','raw.bytes.v1')
             and data==row['text'].encode('utf-8') and _owner.codec.raw_digest(data)==ref['raw_digest']
             and snapshot.read(ref['path'])==data,'actual typed qualified authority, never a caller role label')
        op=_owner.journal.read_operation(snapshot.root,operation_id=cap['operation_id'])
        handle=_owner.history(snapshot.root,op,profile=profile)
        _owner.need(type(handle) in (*_owner.original_host.AUTHENTICATED_TYPES,_owner.published.PublishedHistoryVerification)
             and ref['path']==op['frozen']['request']['material']['handoff_ref']['path']
             and ref['raw_digest']==op['frozen']['request']['material']['handoff_ref']['raw_digest']
             and cap==handle._capsule,
             'actual original qualified authority owner; no caller role')
        snapshot.qualified_family=True
