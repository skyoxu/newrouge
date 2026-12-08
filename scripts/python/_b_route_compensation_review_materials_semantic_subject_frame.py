"""Semantic subject frame."""

from __future__ import annotations

def _close_original_subject_frame(
    _owner, raw, assigned, semantic_witnesses, role, identity, provenance, frame, observations, frames,
    states,
):
    for name, data in raw.items():
        digest = _owner.codec.raw_digest(data)
        if not assigned[name] and (name, digest) in semantic_witnesses:
            role(name, 'semantic:retained_source')
        _owner.require(assigned[name], 'owner-derived role for every original current file', name,
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE)
        entry = {'subject_digest': identity, 'path': name, 'raw_digest': digest,
            'raw_bytes': len(data), 'roles': sorted(assigned[name]), 'document_ref': None,
            'owner_uses': sorted(provenance[name], key=_owner.codec.canonical_digest),
            'semantic_frame_ref': frame['previous_subject'] if 'host:subject' in assigned[name] else None}
        observations.append((entry, data))
        frame['files'].append(entry)
    frames[identity] = frame
    states[identity] = 'complete'
    return identity
