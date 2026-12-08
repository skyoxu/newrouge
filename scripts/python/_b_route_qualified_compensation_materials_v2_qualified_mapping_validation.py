"""Qualified mapping validation."""

from __future__ import annotations

def _validate_mapping(_owner, m, row, node, *, profile):
    fields=('schema_version','claim','frame_digest','historical_subject_digest','historical_public_digest',
        'historical_auth_digest','candidate_digest','carrier_path','carrier_raw_digest','carrier_raw_bytes',
        'owner','ref','source_record','source_record_raw_digest','public_pointer','role','kind')
    if m.get('kind')=='qualified_native':fields+=('public_document_digest',)
    _owner.shape(m,fields,'closed qualified carrier mapping')
    _owner.need(m['schema_version']==_owner.public.descriptor(m['claim'])[2] and m['claim'] in ((_owner.profiles.OLD_CLAIM,) if profile is _owner.profiles.ORIGINAL else (_owner.profiles.OLD_CLAIM,_owner.profiles.PUBLISHED_CLAIM))
         and m['carrier_path']==row['path']
         and m['carrier_raw_digest']==row['raw_digest'] and m['carrier_raw_bytes']==row['raw_bytes']
         and m['owner']=='planning_proof'
         and any(u['owner']==m['owner'] and u['ref']==m['ref'] and u['source']==m['source_record']
                 and u['subject_digest']==m['frame_digest'] for u in row['owner_uses']),'same actual carrier/source/frame identity')
    if node is not None:
        _owner.need(m['kind']=='qualified_native' and m['role']=='semantic:qualified_native_content'
             and m['public_pointer']=='/native_content' and m['ref']==row['path']+'#/proposal/content'
             and m['public_document_digest']==node['raw_digest'],'explicit complete public native fragment')
    else:
        _owner.need(m['kind']=='qualified_opaque' and m['role']=='host:qualified_origin_proof'
             and m['public_pointer'] is None and m['ref']==row['path']+'#/origin_admission',
             'explicit original opaque proof, not a hidden semantic carrier')
