"""Qualified frame inventory."""

from __future__ import annotations

def _index_checked_qualified_frames(_owner, profile, FRAME, ms, documents):
    frames,rows,used = {},[],set()
    for f in ms['frames']:
        _owner.shape(f,('schema_version','subject_digest','operation_id','subject_schema','semantic_fields','operation_view',
            'public_subject_digest','historical_auth_digest','previous_subject','source_subjects','files'),'qualified history frame')
        _owner.need(f['schema_version']==FRAME and f['subject_digest'] not in frames
             and f['subject_schema'] in (*_owner.SUBJECTS,*_owner.ADOPTION_SUBJECTS,_owner.LEGACY_ADOPTION,_owner.LEGACY_COMPENSATION),'unique exact known qualified history frame')
        _owner.need(f['public_subject_digest']==_owner.codec.canonical_digest(f['semantic_fields']),'complete public frame identity')
        if f['subject_schema'] in _owner.ADOPTION_SUBJECTS:
            _owner.check_subject_family(f['subject_schema'],f['semantic_fields'].get('schema_version'))
            _owner.need(f['operation_view']['claim'] in ((_owner.profiles.OLD_CLAIM,) if profile is _owner.profiles.ORIGINAL else (_owner.profiles.OLD_CLAIM,_owner.profiles.PUBLISHED_CLAIM)), 'original profile cannot consume published-only history')
            _owner.public.validate_frame({'schema_version':_owner.public.descriptor(f['operation_view']['claim'])[0],'claim':f['operation_view']['claim'],'operation_id':f['operation_id'],
                'private_subject_digest':f['subject_digest'],'public_subject_digest':f['public_subject_digest'],
                'historical_auth_digest':f['historical_auth_digest'],'operation_view':f['operation_view'],
                'semantic_fields':f['semantic_fields']})
            _owner.need(f['previous_subject'] is None and not f['files'] and not f['source_subjects'],
                 'original qualified positive public leaf')
        elif f['subject_schema'] in (_owner.LEGACY_ADOPTION,_owner.LEGACY_COMPENSATION):
            _owner._validate_legacy_frame(f)
        else:
            _owner.shape(f['semantic_fields'],('schema_version','producer','operation_id','request','preview','policy_identity',
                'original_operation','original_effects','task_definitions'),
                'complete current public business fields')
            _owner.need(f['semantic_fields']['producer']=='compensation','current compensation business producer')
            _owner.journal.validate_operation_request(f['semantic_fields']['request'])
            _owner.journal._operation_schema(f['semantic_fields']['preview'],'Frozen')
            _owner.need(_owner.raw(f['semantic_fields']['preview']['request'])==_owner.raw(f['semantic_fields']['request']),
                 'complete current public request/preview business binding')
            _owner.need(f['operation_view'] is None
                 and f['semantic_fields']['schema_version']==f['subject_schema']
                 and f['semantic_fields']['operation_id']==f['operation_id'],'complete current public business frame')
        _owner.need(f['source_subjects']==sorted(set(f['source_subjects'])),'complete unique source frame links')
        frames[f['subject_digest']] = f
        paths=set()
        for row in f['files']:
            _owner.shape(row,('subject_digest','path','raw_digest','raw_bytes','roles','owner_uses','document_ref','public_mapping'),'qualified file role')
            _owner.codec.validate_reference_path(row['path'])
            _owner.need(row['subject_digest']==f['subject_digest'] and row['path'].casefold() not in paths
                 and type(row['raw_bytes']) is int and row['raw_bytes']>=0
                 and row['roles'] and row['roles']==sorted(set(row['roles']))
                 and set(row['roles'])<=_owner.HOST_ROLES|_owner.SEMANTIC_ROLES,'unaliased known complete file provenance')
            paths.add(row['path'].casefold())
            for use in row['owner_uses']:
                _owner.shape(use,('role','owner','ref','source','subject_digest'),'actual owner provenance')
                _owner.need(use['role'] in _owner.HOST_ROLES|_owner.SEMANTIC_ROLES
                     and all(type(use[k]) is str and use[k] for k in ('owner','ref','source','subject_digest')),
                     'exact actual owner/ref/source/frame role')
            _owner.need({u['role'] for u in row['owner_uses']}==set(row['roles']),'complete role/provenance correspondence')
            semantic=bool(set(row['roles'])&_owner.SEMANTIC_ROLES)
            _owner.need(semantic==(row['document_ref'] is not None),'semantic disclosure must be complete')
            if semantic:
                _owner.need(row['document_ref'] in documents,'complete semantic document node')
                node=documents[row['document_ref']];used.add(row['document_ref'])
                m=row['public_mapping']
                if m is None:
                    _owner.need(row['raw_digest']==node['raw_digest'] and row['raw_bytes']==node['raw_bytes'],
                         'unchanged exact original literal source')
                elif m.get('kind')=='qualified_operation':
                    _owner.shape(m,('kind','historical_subject_digest','historical_auth_digest','carrier_raw_digest','public_document_digest'),
                          'qualified original operation mapping')
                    _owner.need('semantic:original_operation' in row['roles'] and m['carrier_raw_digest']==row['raw_digest']
                         and m['public_document_digest']==node['raw_digest'],'exact original operation public mapping')
                elif m.get('kind')=='qualified_native':
                    _owner._validate_mapping(m,row,node,profile=profile)
                else: _owner.need(False,'known typed public mapping')
            elif row['public_mapping'] is not None:
                _owner._validate_mapping(row['public_mapping'],row,None,profile=profile)
            rows.append(row)
    return frames, rows, used
