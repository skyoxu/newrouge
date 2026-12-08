"""Qualified frame file roles."""

from __future__ import annotations

def _complete_qualified_frame_roles(
    _owner, value, identity, frames, formal, raw_files, spend, role, roles, uses, mapping, carriers,
    semantic_origins, MATERIALS, observations, operation_view, operation_path, frame, states,
):
    for name, owner, reference, source_record in _owner._current_source_set_uses(
            frames, value['preview'], formal, raw_files, spend):
        role(name, 'semantic:declared_source', owner=owner, ref=reference, source=source_record)
    for name,data in raw_files.items():
        witness = (name,_owner.codec.raw_digest(data))
        if not roles[name] and witness in carriers:
            role(name,'host:qualified_origin_proof',owner='newrouge.b-route-qualified-origin-capsule.v1',
                 ref=name,source=name)
        if not roles[name] and witness in semantic_origins:
            role(name,'semantic:retained_source',owner=MATERIALS,ref=name,source=name)
        _owner.need(roles[name],'original owner-derived role for every captured file',name)
        entry = {'subject_digest':identity,'path':name,'raw_digest':witness[1],'raw_bytes':len(data),
            'roles':sorted(roles[name]),'owner_uses':sorted(uses[name],key=_owner.codec.canonical_digest),
            'document_ref':None,'public_mapping':mapping.get(name)}
        observations.append((entry,data,operation_view if name == operation_path else None))
        frame['files'].append(entry)
    frame['source_subjects'].sort()
    states[identity] = 'complete'
    return identity
