"""Qualified role binding validation."""

from __future__ import annotations

def _verify_qualified_role_bindings(_owner, packet, documents, frames, rows):
    for row in rows:
        m=row['public_mapping']
        if m is not None and m['kind'] in ('qualified_native','qualified_opaque'):
            _owner.need(m['historical_subject_digest'] in frames,'known original public source frame')
            leaf=frames[m['historical_subject_digest']]
            _owner.need(leaf['subject_schema'] in _owner.ADOPTION_SUBJECTS
                 and m['historical_public_digest']==leaf['public_subject_digest']
                 and m['candidate_digest']==_owner.codec.canonical_digest(leaf['semantic_fields']['native_content'])
                 and m['historical_auth_digest']==leaf['historical_auth_digest'], 'exact candidate/private/public/auth/source mapping')
            if m['kind']=='qualified_native':
                _owner.need(documents[row['document_ref']]['text']==_owner.raw(leaf['semantic_fields']['native_content']).decode('utf-8'),
                     'full exact original native semantics, not a digest substitute')
            _owner.need(m['frame_digest'] in frames,'actual semantic use frame exists')
            source_frame=frames[m['frame_digest']]
            source_rows=[r for r in source_frame['files'] if r['path']==m['source_record']]
            _owner.need(len(source_rows)==1 and source_rows[0]['raw_digest']==m['source_record_raw_digest']
                 and source_rows[0]['document_ref'] is not None and source_rows[0]['public_mapping'] is None,
                 'complete literal registered source record belongs to its actual owner frame')
        elif m is not None and m['kind']=='qualified_operation':
            _owner.need(m['historical_subject_digest'] in frames,'known full original operation semantic frame')
            previous=frames[m['historical_subject_digest']]
            _owner.need(row['path']==_owner.journal._operation_ref(previous['operation_id'])
                 and previous['historical_auth_digest']==m['historical_auth_digest'],
                 'same actual original operation/public frame/auth')
            view=_owner.codec.strict_json_loads(documents[row['document_ref']]['text'].encode('utf-8'))
            if previous['subject_schema'] in _owner.ADOPTION_SUBJECTS:
                _owner.need(_owner.raw(view)==_owner.raw(previous['operation_view']),'complete positive original adoption operation view')
            elif previous['subject_schema'] in (_owner.LEGACY_ADOPTION,_owner.LEGACY_COMPENSATION):
                _owner.need(view['operation_id']==previous['operation_id']
                     and view['schema_version'] in ('newrouge.b-route-adoption-operation.v1',
                        'newrouge.b-route-compensation-operation.v2'), 'actual unchanged legacy operation family')
                _owner.need(_owner.raw(view['frozen']['targets'])==_owner.raw(_owner._business_fields(previous)['preview']['targets']),
                     'complete unchanged original legacy effects')
                if previous['operation_view'] is not None:
                    _owner.need(_owner.raw(view)==_owner.raw(previous['operation_view']),'complete original legacy operation object')
            else:
                _owner.shape(view,('schema_version','claim','operation_id','operation_schema','operation_raw_digest',
                    'frozen_digest','request_raw_digest','subject_digest','request','allocations','scope_ids','targets'),
                    'new qualified public operation view')
                fields=previous['semantic_fields']
                _owner.need(view['schema_version']==_owner.PREFIX+'public-operation.'+previous['subject_schema'].rsplit('.',1)[1]
                     and view['claim']==(_owner.profiles.subject(fields).claim if previous['subject_schema'] in (_owner.profiles.ORIGINAL.name('subject'),_owner.profiles.PUBLISHED.name('subject')) else
                         'complete_original_owner_public_semantics_with_exact_private_historical_auth')
                     and view['operation_schema']=='newrouge.b-route-compensation-operation.v2'
                     and view['operation_id']==previous['operation_id']
                     and view['subject_digest']==previous['subject_digest']
                     and view['operation_raw_digest']==row['raw_digest']
                     and _owner.raw(view['request'])==_owner.raw(fields['request'])
                     and all(_owner.raw(view[k])==_owner.raw(fields['preview'][k]) for k in ('allocations','scope_ids','targets')),
                     'full exact original qualified compensation business semantics')
    return packet
