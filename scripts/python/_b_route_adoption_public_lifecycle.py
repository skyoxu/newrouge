"""Adoption public lifecycle."""

from __future__ import annotations

from pathlib import Path


def prepare(_owner, root, *, operation_id, request_ref):
    root = Path(root).resolve()
    return _owner._run(root, operation_id, _owner.safe_path(root, request_ref).read_bytes())


def reserve(_owner, root, *, operation_id):
    envelope = _owner.journal.read_operation(Path(root).resolve(), operation_id=operation_id)
    return _owner._run(root, operation_id, _owner.base64.b64decode(envelope['request_raw_base64'], validate=True), reserve_only=True)


def commit_context(_owner, root, *, operation_id):
    """Fresh initial commit admission; later owned writes use its closed intent.

    This does not reserve again or reinterpret a partially applied operation as
    a new before-only adoption. All native locks retain their original owner.
    """
    import _b_route_adoption_review as review
    root = Path(root).resolve()
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    if envelope['schema_version'] == _owner.journal.COMPENSATION_SCHEMA:
        import _b_route_compensation as compensation
        with compensation.commit_context(root, operation_id=operation_id) as captured:
            yield captured
        return
    _owner.require(envelope['state'] == 'reserved', 'reserved original operation', operation_id)
    _owner.validate_operations([envelope])
    request = envelope['frozen']['request']
    subject, support = review.verify_saved(root, request)
    with _owner.capture_completed(root, request['material'], request['review_ref']) as snapshot:
        frozen = _owner.build_frozen(snapshot, request, envelope['frozen']['allocations'])
        _owner.require(_owner.codec.canonical_digest(review.make_subject(snapshot, request, frozen))
                == _owner.codec.canonical_digest(subject), 'current complete reviewed commit context', operation_id,
                _owner.codec.ReasonCode.INPUT_STALE)
        review.bind_review_support(snapshot, support, operation_id)
        frozen['authority_refs'] = sorted([*frozen['authority_refs'], *support], key=lambda row: row['path'])
        _owner.require(_owner.codec.canonical_digest(frozen) == envelope['frozen_digest'],
                'unchanged reserved frozen operation', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
        snapshot.verify()
        yield snapshot, envelope


def inspect(_owner, root, *, operation_id):
    root = Path(root).resolve()
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner.validate_operations([envelope])
    snapshot = _owner.Snapshot(root)
    for ref in envelope['frozen']['authority_refs']:
        snapshot.ref(ref)
    differences = []
    for target in envelope['frozen']['targets']:
        current = snapshot.read(target['path'], optional=True)
        digest = _owner.codec.raw_digest(current) if current is not None else None
        differences.append({'path': target['path'], 'expected_before': target['before_raw_digest'],
            'actual': digest, 'frozen_after': target['after_raw_digest'],
            'matches_before': digest == target['before_raw_digest']})
    snapshot.verify()
    diagnostics = [_owner.codec.Diagnostic(_owner.codec.ReasonCode.INPUT_STALE, _owner.codec.Stage.TARGET,
        operation_id, row['expected_before'], row['actual'], _owner.operation_ref(operation_id)).to_dict()
        for row in differences if not row['matches_before']]
    return {**_owner._result(envelope), 'target_differences': differences, 'diagnostics': diagnostics,
            'status': 'blocked' if diagnostics else 'inspected',
            'eligibility': 'not granted by inspect; reserve revalidates native current proof'}
