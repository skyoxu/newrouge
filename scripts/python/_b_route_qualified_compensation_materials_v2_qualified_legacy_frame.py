"""Qualified legacy frame."""

from __future__ import annotations

def _business_fields(_owner, frame):
    return frame['semantic_fields']['fields'] if frame['subject_schema'] in (_owner.LEGACY_ADOPTION,_owner.LEGACY_COMPENSATION) else frame['semantic_fields']


def _validate_legacy_frame(_owner, frame):
    w=frame['semantic_fields']
    _owner.shape(w,('schema_version','original_subject_schema','operation_id','private_subject_digest','fields'),
          'explicit unchanged legacy public subject wrapper')
    _owner.need(w['schema_version']==_owner.LEGACY_PUBLIC and w['original_subject_schema']==frame['subject_schema']
         and w['operation_id']==frame['operation_id'] and w['private_subject_digest']==frame['subject_digest'],
         'same original legacy owner/version identity; not qualified adoption')
    fields=w['fields']
    if frame['subject_schema']==_owner.LEGACY_ADOPTION:
        allowed=('schema_version','operation_id','request','policy_identity','preview','native_content','prepared',
            'protection','related_records','task_definitions','authority_files','target_before_files',
            'affected_catalog','native_threads','native_turns')
        if 'native_capture' in fields:allowed+=('native_capture',)
        _owner.shape(fields,allowed,'complete original legacy adoption fields')
        _owner.need(frame['previous_subject'] is None and frame['operation_view'] is not None,'complete original legacy adoption leaf')
    else:
        _owner.shape(fields,('schema_version','producer','operation_id','request','preview','policy_identity',
            'original_operation','original_effects','task_definitions','native_threads','native_turns'),
            'complete original legacy compensation fields')
        _owner.need(frame['operation_view'] is None,'original legacy compensation through its full effect chain')
    _owner.need(fields['schema_version']==frame['subject_schema'] and fields['operation_id']==frame['operation_id']
         and frame['historical_auth_digest'] is not None,'actual old ticket replayed under its original strict verifier')
    for authority in fields.get('authority_files',[]):
        if authority.get('schema_version')==_owner.AUTHORITY_VIEW:
            _owner.shape(authority,('schema_version','reference','carrier_schema','carrier_raw_digest','semantic_frame_ref',
                'public_subject_digest','historical_auth_digest'),'typed qualified authority public view')
            _owner.need(authority['carrier_schema']=='newrouge.b-route-qualified-origin-capsule.v1'
                 and authority['reference']['schema_version'] in ('newrouge.b-route-qualified-origin-capsule.v1','raw.bytes.v1')
                 and authority['reference']['raw_digest']==authority['carrier_raw_digest'],
                 'exact private qualified authority carrier identity')
        else:
            _owner.shape(authority,('reference','raw_base64','text'),'complete original nonqualified authority')
            _owner.need(authority['reference']['schema_version']!='newrouge.b-route-qualified-origin-capsule.v1',
                 'qualified private authority is never dumped in legacy fields')
            data=_owner.base64.b64decode(authority['raw_base64'],validate=True)
            _owner.need(data==authority['text'].encode('utf-8')
                 and _owner.codec.raw_digest(data)==authority['reference']['raw_digest'],'complete original authority bytes')
            try:actual=_owner.codec.strict_json_loads(data)
            except _owner.codec.CodecError:actual=None
            _owner.need(not(type(actual) is dict and actual.get('schema_version')=='newrouge.b-route-qualified-origin-capsule.v1'),
                 'caller raw-bytes label cannot dump private qualified capsule')
