"""Semantic subject file reads."""

from __future__ import annotations

def _decode_original_subject_files(_owner, identity, value):
    _owner.shape(value, ('schema_version', 'producer', 'operation_id', 'request', 'preview', 'policy_identity',
        'original_operation', 'original_effects', 'current_files', 'task_definitions',
        'native_threads', 'native_turns'), 'complete compensation subject')
    _owner.require(type(value['current_files']) is dict, 'complete current-file map', identity)
    raw, assigned, provenance, aliases = {}, {}, {}, set()
    for name, encoded in value['current_files'].items():
        _owner.codec.validate_reference_path(name)
        _owner.require(name.casefold() not in aliases, 'unaliased current-file names', name)
        aliases.add(name.casefold())
        _owner.require(type(encoded) is str, 'original base64 bytes', name)
        try:
            raw[name] = _owner.base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            _owner.require(False, 'intact original file bytes', name)
        assigned[name] = set()
        provenance[name] = []
    return raw, assigned, provenance
