"""Semantic review packet."""

from __future__ import annotations

def _assemble_semantic_review_packet(
    _owner, subject, frames, bodies, observations, semantic_witnesses, semantic_origins, visit, checks,
):
    root = visit(subject)
    # A semantic role found in any ancestor wins for the same path and exact
    # bytes in every frame. Legitimate historical Task status images remain
    # separate nodes/frames, never merged by path alone.
    for entry, data in observations:
        if (entry['path'], entry['raw_digest']) in semantic_witnesses:
            inherited = semantic_origins[(entry['path'], entry['raw_digest'])]
            entry['roles'] = sorted(set(entry['roles']) | {use['role'] for use in inherited} | {'semantic:retained_source'})
            try:
                text = data.decode('utf-8', errors='strict')
            except UnicodeDecodeError:
                _owner.require(False, 'complete UTF-8 semantic source or explicit future adapter', entry['path'])
            node = {'raw_digest': entry['raw_digest'], 'raw_bytes': len(data), 'text': text}
            _owner.require(entry['raw_digest'] not in bodies or bodies[entry['raw_digest']] == node,
                    'one exact byte node per identity', entry['path'])
            bodies[entry['raw_digest']] = node
            entry['document_ref'] = entry['raw_digest']
            retained = {'role': 'semantic:retained_source', 'owner': _owner.MATERIALS, 'ref': entry['raw_digest'],
                        'source': entry['path'], 'subject_digest': entry['subject_digest']}
            entry['owner_uses'] = sorted({_owner.codec.canonical_digest(use): use
                for use in [*entry['owner_uses'], *inherited, retained]}.values(), key=_owner.codec.canonical_digest)
    ordered = sorted(frames)
    materials = {'schema_version': _owner.MATERIALS, 'full_subject_digest': root,
        'frames': [frames[key] for key in ordered], 'documents': [bodies[key] for key in sorted(bodies)]}
    roles = {'schema_version': _owner.ROLES, 'full_subject_digest': root,
        'files': [_owner.deepcopy(entry) for entry, _ in sorted(observations, key=lambda pair:
                  (pair[0]['subject_digest'], pair[0]['path']))]}
    presentation = {'schema_version': _owner.PRESENTATION, 'claim': _owner.CLAIM, 'full_subject_digest': root,
        'materials_digest': _owner.codec.canonical_digest(materials), 'roles_digest': _owner.codec.canonical_digest(roles),
        'policy_identity': subject['policy_identity'], 'required_checks': sorted(checks)}
    packet = {'schema_version': _owner.PACKET, 'presentation': presentation, 'roles': roles, 'materials': materials}
    _owner.validate(packet)
    return packet
