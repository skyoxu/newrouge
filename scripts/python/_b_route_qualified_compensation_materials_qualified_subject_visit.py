"""Qualified subject visit."""

from __future__ import annotations

from _b_route_qualified_compensation_materials_qualified_declared_source_roles import _admit_declared_qualified_sources
from _b_route_qualified_compensation_materials_qualified_formal_record_roles import _assign_qualified_formal_record_roles
from _b_route_qualified_compensation_materials_qualified_frame_file_roles import _complete_qualified_frame_roles
from _b_route_qualified_compensation_materials_qualified_private_sources import _read_current_qualified_private_sources
from _b_route_qualified_compensation_materials_qualified_saved_history import _admit_qualified_saved_history


def _visit_qualified_subject(
    _owner, value, verified, frame_context, states, frames, qualified_leaf, legacy_projection, bindings,
    retain, root, resolve_private_file, history, visit, operation_mappings, spend, observations,
    semantic_origins, carriers, semantic_mappings, bodies, LegacyHistory,
):
    identity = _owner.codec.canonical_digest(value)
    _owner.need(states.get(identity) != 'active', 'acyclic complete qualified history')
    if identity in frames:
        return identity
    if value.get('schema_version') == _owner.ADOPTION_SUBJECT:
        _owner.need(verified is not None, 'actual original v2 verifier handle')
        return qualified_leaf(verified.operation(), verified)
    if value.get('schema_version')==_owner.LEGACY_ADOPTION:
        _owner.need(verified is not None,'actual unchanged legacy saved owner handle')
        key=retain(verified);source_subjects=[]
        fields=legacy_projection(value,identity,source_subjects)
        frames[identity]={'schema_version':_owner.FRAME,'subject_digest':identity,'operation_id':value['operation_id'],
            'subject_schema':_owner.LEGACY_ADOPTION,'semantic_fields':fields,'operation_view':verified.operation_view(),
            'public_subject_digest':_owner.codec.canonical_digest(fields),
            'historical_auth_digest':_owner.codec.canonical_digest(bindings[key]),'previous_subject':None,
            'source_subjects':sorted(source_subjects),'files':[]}
        states[identity]='complete'
        return identity
    raw_files, roles, uses, private_owners, private_source_leaves = _read_current_qualified_private_sources(
        _owner, identity, value, states, qualified_leaf, retain, spend, resolve_private_file, root,
    )

    def role(name, tag, *, owner, ref, source):
        _owner.need(name in raw_files and tag in _owner.HOST_ROLES | _owner.SEMANTIC_ROLES, 'complete known owned file role', name)
        roles[name].add(tag)
        use = {'role':tag,'owner':owner,'ref':ref,'source':source,'subject_digest':identity}
        if use not in uses[name]: uses[name].append(use)
        spend(24 + sum(len(str(v)) for v in use.values()), 'owner_role')
        if tag in _owner.SEMANTIC_ROLES:
            semantic_origins.setdefault((name,_owner.codec.raw_digest(raw_files[name])), []).append(use)

    original, saved, previous, operation_path, operation_view, frame, mapping = _admit_qualified_saved_history(
        _owner, identity, value, frames, verified, retain, legacy_projection, bindings, raw_files,
        private_owners, private_source_leaves, root, role, history, visit, operation_mappings,
    )
    private_support, formal = _assign_qualified_formal_record_roles(
        _owner, value, raw_files, private_owners, role, saved, original, operation_path, spend,
    )
    _admit_declared_qualified_sources(
        _owner, value, qualified_leaf, raw_files, private_owners, root, role, saved, previous,
        operation_path, frame, mapping, private_support, formal, history, frame_context, carriers,
        semantic_mappings, bodies, LegacyHistory,
    )
    return _complete_qualified_frame_roles(
        _owner, identity, raw_files, role, roles, uses, mapping, carriers, semantic_origins,
        observations, operation_view, operation_path, frame, states,
    )
