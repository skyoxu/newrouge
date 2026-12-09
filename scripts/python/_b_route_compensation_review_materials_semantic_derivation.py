"""Semantic derivation."""

from __future__ import annotations

from _b_route_compensation_review_materials_semantic_initial_evidence_roles import _assign_original_formal_evidence_roles
from _b_route_compensation_review_materials_semantic_original_owner_verification import _verify_original_owner_materials
from _b_route_compensation_review_materials_semantic_review_packet import _assemble_semantic_review_packet
from _b_route_compensation_review_materials_semantic_subject_file_reads import _decode_original_subject_files
from _b_route_compensation_review_materials_semantic_subject_frame import _close_original_subject_frame
from _b_route_compensation_review_materials_semantic_subject_source_roles import _assign_declared_semantic_source_roles


def derive(_owner, subject, *, verify_review, checks):
    """Build from complete subjects and a mandatory original-owner verifier.

    verify_review(original_operation) returns that owner's checked subject,
    exact support byte map and roles. A path spelling alone never creates a
    host-only role. Callers cannot supply role overrides.
    """
    _owner.require(callable(verify_review), 'original saved-review verifier', 'unavailable')
    _owner.require(subject.get('schema_version') == _owner.COMP_SUBJECT, _owner.COMP_SUBJECT, subject.get('schema_version'))
    frames, states, bodies, observations = {}, {}, {}, []
    semantic_witnesses, semantic_origins = set(), {}

    def visit(value):
        identity = _owner.codec.canonical_digest(value)
        _owner.require(states.get(identity) != 'active', 'acyclic historical subject graph', identity)
        if identity in frames:
            return identity
        states[identity] = 'active'
        version = value.get('schema_version')
        _owner.require(version in (_owner.COMP_SUBJECT, _owner.OLD_SUBJECT), 'known original subject owner/version', version)
        frame = {'subject_digest': identity, 'operation_id': value['operation_id'],
            'subject_schema': version, 'semantic_fields': {key: _owner.deepcopy(item) for key, item in value.items()
                if key != 'current_files'}, 'previous_subject': None, 'files': []}
        if version == _owner.OLD_SUBJECT:
            # v1's native content, protection, Task definitions, before bytes,
            # explicit authority text/raw and all other original fields remain.
            frames[identity] = frame
            states[identity] = 'complete'
            return identity
        raw, assigned, provenance = _decode_original_subject_files(_owner, identity, value)

        def role(name, tag, *, owner=None, ref=None, source=None):
            _owner.require(name in raw, 'complete owner-required original file', name)
            _owner.require(tag in _owner.HOST_ROLES | _owner.SEMANTIC_ROLES, 'known evidence role', tag)
            assigned[name].add(tag)
            use = {'role': tag, 'owner': owner or tag, 'ref': ref or name,
                   'source': source or name, 'subject_digest': identity}
            if use not in provenance[name]:
                provenance[name].append(use)
            if tag in _owner.SEMANTIC_ROLES:
                witness = (name, _owner.codec.raw_digest(raw[name]))
                semantic_witnesses.add(witness)
                origins = semantic_origins.setdefault(witness, [])
                if use not in origins:
                    origins.append(use)

        original, operation_path = _verify_original_owner_materials(
            _owner, value, frame, raw, verify_review, role, visit,
        )

        # Registered formal schema/path adapters establish observed record
        # roles. They do not claim every observed immutable row was published.
        formal = _assign_original_formal_evidence_roles(
            _owner, raw, role, identity, original, operation_path, value,
        )

        _assign_declared_semantic_source_roles(_owner, raw, role, formal)
        return _close_original_subject_frame(
            _owner, raw, assigned, semantic_witnesses, role, identity, provenance, frame, observations,
            frames, states,
        )

    return _assemble_semantic_review_packet(
        _owner, subject, frames, bodies, observations, semantic_witnesses, semantic_origins, visit,
        checks,
    )
