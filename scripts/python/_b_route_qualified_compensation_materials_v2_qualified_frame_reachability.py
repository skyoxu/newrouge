"""Qualified frame reachability."""

from __future__ import annotations

def _verify_qualified_frame_reachability(_owner, SUBJECT, p, rs, documents, frames, rows, used):
    _owner.need(used==set(documents) and p['full_subject_digest'] in frames
         and frames[p['full_subject_digest']]['subject_schema']==SUBJECT,
         'new packet has a current qualified compensation root and no omitted/unrelated documents')
    _owner.need(sorted(rows,key=lambda row:(row['subject_digest'],row['path']))==rs['files'],'exact roles/frame reverse mapping')
    _owner.need(all(u['subject_digest'] in frames for row in rows for u in row['owner_uses']),'complete actual provenance frames')
    reached,active=set(),set()
    def walk(key):
        _owner.need(key in frames and key not in active,'known acyclic complete history/source graph')
        if key in reached:return
        active.add(key);f=frames[key]
        if f['previous_subject'] is not None:walk(f['previous_subject'])
        for child in f['source_subjects']:walk(child)
        active.remove(key);reached.add(key)
    walk(p['full_subject_digest']);_owner.need(reached==set(frames),'no hidden or unrelated history frames')
    for key,f in frames.items():
        if f['subject_schema'] in _owner.SUBJECTS:
            _owner.need((f['historical_auth_digest'] is None)==(key==p['full_subject_digest']),
                 'new current frame is not its own saved proof; historical frames have actual auth')
    for f in frames.values():
        if f['subject_schema'] in (_owner.LEGACY_ADOPTION,_owner.LEGACY_COMPENSATION):
            for authority in _owner._business_fields(f).get('authority_files',[]):
                if authority.get('schema_version')!=_owner.AUTHORITY_VIEW:continue
                target=authority['semantic_frame_ref']
                _owner.need(target in frames and target in f['source_subjects']
                     and frames[target]['subject_schema'] in _owner.ADOPTION_SUBJECTS
                     and authority['public_subject_digest']==frames[target]['public_subject_digest']
                     and authority['historical_auth_digest']==frames[target]['historical_auth_digest']
                     and authority['reference']['path']==_owner.qualified_origin.capsule_path(frames[target]['operation_id']),
                     'complete original positive qualified authority frame, never private raw substitution')
        if f['previous_subject'] is not None:
            fields=_owner._business_fields(f);previous=frames[f['previous_subject']]
            _owner.need(fields['request']['compensates']['operation_id']==previous['operation_id'],
                 'exact original operation relation through complete history')
            owned=[r for r in f['files'] if 'semantic:original_operation' in r['roles']
                   and r['path']==_owner.journal._operation_ref(previous['operation_id'])]
            _owner.need(len(owned)==1 and owned[0]['document_ref'] in documents,'complete original operation public semantic node')
            opview=_owner.codec.strict_json_loads(documents[owned[0]['document_ref']]['text'].encode('utf-8'))
            _owner.need(_owner.raw(fields['original_operation'])==_owner.raw(opview),'actual operation view appears unchanged in its current frame')
            effects=opview['targets'] if previous['subject_schema'] in (*_owner.SUBJECTS,*_owner.ADOPTION_SUBJECTS) else opview['frozen']['targets']
            _owner.need(_owner.raw(fields['original_effects'])==_owner.raw(effects),'complete exact original effects, without omission')
