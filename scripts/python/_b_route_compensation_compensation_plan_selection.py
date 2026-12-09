"""Compensation plan selection."""

from __future__ import annotations

def _formal(_owner, snapshot, bundle, ref):
    value = bundle.reference(ref)
    _owner.require(ref['path'] in bundle.records, 'actual formal reference', ref['path'])
    snapshot.read(ref['path'])
    return _owner.deepcopy(value)


def _proven_selection(_owner, bundle, ref):
    """An orphan matching a schema is not a previously published semantic source."""
    value = bundle.reference(ref)
    raw = bundle.bytes.read(ref['path'])
    proven = any(record['schema_version'] == 'newrouge.b-route-commit.v1' and any(
        row['path'] == ref['path'] and row['after_digest'] == _owner.codec.raw_digest(raw)
        and row['verification_mode'] == 'immutable_bytes' for row in record['targets'])
        for record in bundle.records.values())
    _owner.require(proven, 'selection sealed by the actual formal receipt chain; use adoption for new meaning', ref['path'])
    return _owner.deepcopy(value)


def _preserve_plan(_owner, current, selected, original):
    """Choose existing fields, preserving cumulative IDs and later edits."""
    def meaning(value):
        value = _owner.deepcopy(value)
        for child in _owner.records._walk(value):
            if child.get('owner_plan_id') == current['plan_id'] and 'owner_revision' in child:
                child['owner_revision'] = None
        return value
    for field in _owner.SEMANTICS:
        if meaning(current[field]) != meaning(selected[field]):
            _owner.require(original is not None and meaning(current[field]) == meaning(original[field]),
                    'later legitimate edits preserved; select current semantics or use adoption', field,
                    _owner.codec.ReasonCode.INPUT_STALE)
    for field, key in (('requirements', 'requirement_id'),):
        _owner.require({row[key] for row in current[field]} <= {row[key] for row in selected[field]},
                'cumulative Requirement IDs retained', field)
    for family in ('flows', 'commands', 'states'):
        _owner.require({row['id'] for row in current['definitions'][family]}
                <= {row['id'] for row in selected['definitions'][family]},
                'cumulative definition identities retained', family)
    for field in ('requirement_evidence', 'evidence_source_refs'):
        _owner.require(all(row in selected[field] for row in current[field]), 'cumulative evidence retained', field)
