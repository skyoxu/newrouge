"""Qualified full derivation."""

from __future__ import annotations

from _b_route_qualified_compensation_materials_v2_qualified_derive_profile import _initialize_qualified_derivation
from _b_route_qualified_compensation_materials_v2_qualified_final_packet import _assemble_qualified_derived_packet
from _b_route_qualified_compensation_materials_v2_qualified_legacy_projection import _project_legacy_qualified_authority
from _b_route_qualified_compensation_materials_v2_qualified_subject_visit import _visit_qualified_subject


def derive(_owner, root, subject, *, checks, work, context):
    profile, MATERIALS, ROLES, PRESENTATION, PACKET, FRAME, CLAIM, AUTH, work, frames, bodies, states, handles, bindings, observations, semantic_origins, carriers, semantic_mappings, operation_mappings, history, resolve_private_file, LegacyHistory, action = _initialize_qualified_derivation(
        _owner, subject, work,
    )

    def spend(n, phase):
        work.spend(n, phase='qualified.derive.' + phase)

    def document(data):
        spend(len(data) * 2 + 8, 'semantic.utf8.hash')
        text = data.decode('utf-8', errors='strict')
        digest = _owner.codec.raw_digest(data)
        node = {'raw_digest': digest, 'raw_bytes': len(data), 'text': text}
        _owner.need(digest not in bodies or _owner.ordered(bodies[digest]) == _owner.ordered(node), 'exact semantic byte node')
        bodies[digest] = node
        return digest

    def retain(handle):
        identity = handle.identity()
        if identity not in handles:
            handles[identity] = handle
            bindings[identity] = handle.binding()
        return identity

    def qualified_leaf(operation, handle):
        key = retain(handle)
        private = handle.subject()
        identity = _owner.codec.canonical_digest(private)
        if identity not in frames:
            view = _owner.public.frame(root, operation, handle)
            _owner.public.validate_frame(view)
            frames[identity] = {'schema_version': FRAME, 'subject_digest': identity,
                'operation_id': private['operation_id'], 'subject_schema': private['schema_version'],
                'semantic_fields': view['semantic_fields'], 'operation_view': view['operation_view'],
                'public_subject_digest': view['public_subject_digest'],
                'historical_auth_digest': _owner.codec.canonical_digest(bindings[key]),
                'previous_subject': None, 'source_subjects': [], 'files': []}
            states[identity] = 'complete'
        cap_ref = operation['frozen']['request']['material']['handoff_ref']
        carriers[(cap_ref['path'], cap_ref['raw_digest'])] = (operation, handle, identity)
        return identity

    def legacy_projection(value, identity, source_subjects):
        return _project_legacy_qualified_authority(
            _owner, value, identity, source_subjects, root, history, profile, context, qualified_leaf,
            retain, frames, bindings,
        )

    def visit(value, verified=None, frame_context=None):
        return _visit_qualified_subject(
            _owner, value, verified, frame_context, states, frames, qualified_leaf, legacy_projection,
            FRAME, bindings, retain, root, resolve_private_file, profile, context, history, visit,
            operation_mappings, spend, observations, semantic_origins, carriers, semantic_mappings,
            bodies, LegacyHistory, MATERIALS,
        )

    return _assemble_qualified_derived_packet(
        _owner, subject, MATERIALS, ROLES, PRESENTATION, PACKET, CLAIM, AUTH, work, frames, bodies, handles,
        bindings, observations, semantic_origins, semantic_mappings, operation_mappings, context, visit,
        action, document, checks,
    )
