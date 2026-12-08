"""Qualified final packet."""

from __future__ import annotations

def _assemble_qualified_derived_packet(
    _owner, subject, MATERIALS, ROLES, PRESENTATION, PACKET, CLAIM, AUTH, work, frames, bodies, handles,
    bindings, observations, semantic_origins, semantic_mappings, operation_mappings, context, visit, action,
    document, checks,
):
    with action():
        full = visit(subject,frame_context=context)
    for entry,data,op_view in observations:
        witness = (entry['path'],entry['raw_digest'])
        inherited = semantic_origins.get(witness,[])
        if inherited:
            entry['roles'] = sorted(set(entry['roles']) | {row['role'] for row in inherited})
            entry['owner_uses'] = sorted({_owner.codec.canonical_digest(v):v for v in [*entry['owner_uses'],*inherited]}.values(),
                                       key=_owner.codec.canonical_digest)
        if set(entry['roles']) & _owner.SEMANTIC_ROLES:
            m = entry['public_mapping']
            if witness in operation_mappings and m is None:
                m,op_view=operation_mappings[witness];m=_owner.deepcopy(m);entry['public_mapping']=m
            if witness in semantic_mappings and (m is None or m['kind']=='qualified_opaque'):
                m=_owner.deepcopy(semantic_mappings[witness]);entry['public_mapping']=m
            if m is None: entry['document_ref'] = document(data)
            elif m['kind'] == 'qualified_operation': entry['document_ref'] = document(_owner.raw(op_view))
            elif m['kind'] == 'qualified_native': entry['document_ref'] = m['public_document_digest']
            else: _owner.need(False,'opaque proof cannot also acquire an unknown semantic use',entry['path'])
    # Every explicit source frame is complete and independently authenticated.
    materials = {'schema_version':MATERIALS,'full_subject_digest':full,
        'frames':[frames[k] for k in sorted(frames)],'documents':[bodies[k] for k in sorted(bodies)]}
    roles_value = {'schema_version':ROLES,'full_subject_digest':full,
        'files':[_owner.deepcopy(row) for row,_,_ in sorted(observations,key=lambda item:(item[0]['subject_digest'],item[0]['path']))]}
    auth = {'schema_version':AUTH,'full_subject_digest':full,'histories':{k:bindings[k] for k in sorted(bindings)}}
    auth_metric=_owner.compact._json_preflight(auth,work)
    subject_metric=_owner.compact._json_preflight(subject,work)
    _owner.accounting._live(work,'qualified.auth.digest.live',(auth_metric,subject_metric),(2*auth_metric[5],))
    work.spend(2*auth_metric[5]+auth_metric[1],phase='qualified.auth.digest')
    p = {'schema_version':PRESENTATION,'claim':CLAIM,'full_subject_digest':full,
        'policy_identity':subject['policy_identity'],'required_checks':sorted(checks),
        'materials_digest':_owner.codec.canonical_digest(materials),'roles_digest':_owner.codec.canonical_digest(roles_value),
        'historical_auth_digest':_owner.codec.canonical_digest(auth)}
    packet = {'schema_version':PACKET,'presentation':p,'roles':roles_value,'materials':materials}
    _owner.validate(packet,work=work)
    return _owner.Derived(_owner._MINT,packet,auth,subject,list(handles.values()),work,context)
