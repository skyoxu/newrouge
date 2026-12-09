"""Compensation original review."""

from __future__ import annotations

def _unique_refs(_owner, rows):
    return sorted({_owner.codec.canonical_digest(row): row for row in rows}.values(), key=lambda row: row['path'])


def _original_review(_owner, snapshot, operation, *, profile):
    """Bind immutable original review bytes, without replaying stale authority.

    The new review is independent of both the original native producer and
    host review. Mutable original run/source freshness is not an exemption or
    a prerequisite for compensating the exact stale claim.
    """
    from _b_route_qualified_compensation_dispatch import for_operation
    if profile is _owner.profiles.PUBLISHED:
        import _b_route_published_compensation_review as qualified
    else:
        qualified=for_operation(operation)
    if qualified.selected(operation):
        return qualified.original_review(snapshot, operation)
    request = operation['frozen']['request']
    ref = request.get('host_review_ref')
    _owner.require(type(ref) is dict, 'original independently reviewed operation identity', operation['operation_id'])
    # Re-prove the saved version's original exact request/runtime evidence.
    # This does not re-admit stale native authority or call a model.
    _owner.review.verify_saved(snapshot.root, request)
    proof = snapshot.ref(ref)
    subject_path = _owner.review.location(operation['operation_id']) + '/subject.json'
    subject_raw = snapshot.read(subject_path)
    subject = _owner.codec.strict_json_loads(subject_raw)
    _owner.require(proof.get('operation_id') == operation['operation_id']
            and proof.get('subject_digest') == _owner.codec.canonical_digest(subject)
            and subject.get('operation_id') == operation['operation_id']
            and subject.get('request') == _owner.review.request_body(request),
            'complete original raw review subject and request', operation['operation_id'])
    for support in proof['files']:
        snapshot.ref(support)
    expected = _owner.deepcopy(subject['preview'])
    expected['request'] = request
    expected['authority_refs'] = sorted([*expected['authority_refs'], ref, *proof['files']], key=lambda row: row['path'])
    _owner.require(_owner.codec.canonical_digest(expected) == operation['frozen_digest'],
            'original reviewed frozen effects and authority identities', operation['operation_id'])
    qualified.consider_legacy_authorities(snapshot, subject)
    threads = set(subject['native_threads'])
    turns = set(subject['native_turns'])
    ev = proof.get('evidence')
    if type(ev) is dict:
        if type(ev.get('thread_id')) is str:
            threads.add(ev['thread_id'])
        if type(ev.get('segments')) is list:
            for seg in ev['segments']:
                if type(seg) is dict and type(seg.get('thread_id')) is str:
                    threads.add(seg['thread_id'])
    return sorted(threads), sorted(turns)
