"""Qualified derive profile."""

from __future__ import annotations

def _initialize_qualified_derivation(_owner, subject, work):
    from _b_route_qualified_compensation_review_v2 import history, action, LegacyHistory, resolve_private_file
    profile = _owner.profiles.subject(subject)
    SUBJECT = profile.name('subject')
    MATERIALS = profile.name('materials')
    ROLES = profile.name('roles')
    PRESENTATION = profile.name('presentation')
    PACKET = profile.name('packet')
    FRAME = profile.name('frame')
    CLAIM = profile.claim
    AUTH = profile.name('historical-auth')
    work = _owner.compact._work(work)
    _owner.need(subject.get('schema_version') == SUBJECT and subject.get('producer') == 'compensation',
         'explicit qualified compensation subject')
    frames, bodies, states, handles, bindings = {}, {}, {}, {}, {}
    observations, semantic_origins, carriers, semantic_mappings, operation_mappings = [], {}, {}, {}, {}
    return profile, MATERIALS, ROLES, PRESENTATION, PACKET, FRAME, CLAIM, AUTH, work, frames, bodies, states, handles, bindings, observations, semantic_origins, carriers, semantic_mappings, operation_mappings, history, resolve_private_file, LegacyHistory, action
