"""Compensation context and verification."""

from __future__ import annotations

def _commit_context_body(_owner, root, *, operation_id):
    envelope = _owner.journal.read_operation(root, operation_id=operation_id)
    _owner.require(envelope['state'] == 'reserved', 'reserved reviewed compensation', operation_id)
    request = envelope['frozen']['request']
    subject, support = _owner.review.verify_saved(root, request)
    profile = _owner.profiles.subject(subject) if subject['schema_version'] in (_owner.profiles.ORIGINAL.name('subject'),_owner.profiles.PUBLISHED.name('subject')) else _owner.profiles.ORIGINAL
    snapshot, frozen = _owner.build(root, _owner.review.request_body(request), allocations=envelope['frozen']['allocations'],review_profile=profile)
    _owner.require(_owner.make_subject(snapshot, _owner.review.request_body(request), frozen) == subject,
            'same current formal chain and reviewed compensation', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
    import _b_route_qualified_compensation_dispatch as qualified
    qualified.bind_action(snapshot)
    frozen['request'] = request
    for ref in support:
        snapshot.ref(ref)
    frozen['authority_refs'] = sorted([*frozen['authority_refs'], *support], key=lambda row: row['path'])
    _owner.require(frozen == envelope['frozen'], 'original complete frozen compensation', operation_id)
    yield snapshot, envelope


def verify_observations(_owner, root, envelope, intent, *, facts, published):
    """Replay saved current-before and permit only this owner's exact effects."""
    from _b_route_commit import _read, _decode, _digest, _catalog_frame
    subject = _owner.review.read_subject(root, envelope['operation_id'])
    _owner.require(subject['schema_version'] in (_owner.SUBJECT,_owner.profiles.ORIGINAL.name('subject'),_owner.profiles.PUBLISHED.name('subject')) and subject['policy_identity'] == intent['policy_identity'],
            'current compensation rules and original reviewed subject', envelope['operation_id'], _owner.codec.ReasonCode.INPUT_STALE)
    expected = _owner.deepcopy(subject['preview'])
    expected['request'] = envelope['frozen']['request']
    proof_ref = expected['request'].get('host_review_ref')
    _owner.require(type(proof_ref) is dict and type(proof_ref.get('path')) is str,
            'valid compensation host review reference', envelope['operation_id'])
    proof = _owner.codec.strict_json_loads(_read(root, proof_ref['path']))
    _owner.require(type(proof) is dict and type(proof.get('files')) is list,
            'valid compensation host review proof', envelope['operation_id'])
    expected['authority_refs'] = sorted([*expected['authority_refs'], proof_ref, *proof['files']], key=lambda row: row['path'])
    _owner.require(_owner.codec.canonical_digest(expected) == envelope['frozen_digest'],
            'exact reviewed compensation and support closure', envelope['operation_id'])
    _owner.require(_owner.codec.raw_digest(_decode(intent['catalog_before'])) == envelope['frozen']['compensation']['current_catalog_digest'],
            'reviewed original current catalog image', envelope['operation_id'])
    permitted = {row['path']: {row['before_raw_digest'], row['after_raw_digest']} for row in envelope['frozen']['targets']}
    if subject['schema_version'] in (_owner.profiles.ORIGINAL.name('subject'),_owner.profiles.PUBLISHED.name('subject')):
        from _b_route_qualified_compensation_review_v2 import restore_captured_files, _inputs
        context = _inputs(root,subject,proof=proof) if subject['schema_version'] == _owner.profiles.PUBLISHED.name('subject') else None
        captured = restore_captured_files(root, subject,context=context)
    else:
        captured = {name: _owner.base64.b64decode(encoded,validate=True) for name,encoded in subject['current_files'].items()}
    for name, data in captured.items():
        if name == _owner.records.CATALOG_PATH:
            continue
        actual = _digest(_read(root, name, optional=True))
        _owner.require(actual in permitted.get(name, {_owner.codec.raw_digest(data)}),
                'unchanged reviewed source/current-before or owned exact effect', name, _owner.codec.ReasonCode.INPUT_STALE)
        facts.file(str(root / name), actual)
    for ref in envelope['frozen']['authority_refs']:
        if ref['path'] != _owner.records.CATALOG_PATH:
            actual = _digest(_read(root, ref['path'], optional=True))
            _owner.require(actual in permitted.get(ref['path'], {ref['raw_digest']}),
                    ref['raw_digest'], ref['path'], _owner.codec.ReasonCode.INPUT_STALE)
            facts.file(str(root / ref['path']), actual)
    for target in envelope['frozen']['targets']:
        checked = _owner.journal.classify_frozen_target(root, target)
        facts.file(str(root / target['path']), checked['actual_raw_digest'])
    actual_catalog = _read(root, _owner.records.CATALOG_PATH)
    expected_catalog = _decode(intent['catalog_after']) if published else _decode(intent['catalog_before'])
    if actual_catalog != expected_catalog and (published or actual_catalog != _decode(intent['catalog_after'])):
        _owner.require(_catalog_frame(root, envelope, actual_catalog, intent['before_files'])
                == _catalog_frame(root, envelope, expected_catalog, intent['before_files']),
                'unchanged related formal chain after unrelated publication', _owner.records.CATALOG_PATH, _owner.codec.ReasonCode.INPUT_STALE)
    _owner.require(_catalog_frame(root, envelope, _decode(intent['catalog_before']), intent['before_files'],
                           origins_raw=_decode(intent['origins_before'])) == intent['catalog_frame'],
            'exact original current-before frame', envelope['operation_id'])
    facts.file(str(root / _owner.records.CATALOG_PATH), _digest(actual_catalog))


def prove_resolution(_owner, root, successor, original, graph):
    """Actual terminal evidence alone releases this exact immutable old claim."""
    _owner.validate_relation(successor['frozen'], graph['operations'])
    _owner.require(successor['operation_id'] in graph['terminals'], 'actual complete successor proof', successor['operation_id'])
    intent = graph['intents'][successor['operation_id']]
    subject, support = _owner.review.verify_saved(root, successor['frozen']['request'])
    expected = _owner.deepcopy(subject['preview'])
    expected['request'] = successor['frozen']['request']
    expected['authority_refs'] = sorted([*expected['authority_refs'], *support], key=lambda row: row['path'])
    _owner.require(expected == successor['frozen'], 'independently reviewed exact terminal compensation', successor['operation_id'])
    _owner.require(subject['original_operation'] == original and subject['original_effects'] == original['frozen']['targets'],
            'exact original immutable relation in terminal subject', original['operation_id'])
    # terminal_valid already proves receipt, publication chain and actual current
    # formal bundle. Do not replay old stale effects or require mutable old input.
    _owner.require(intent['receipt']['operation_digest'] == successor['frozen_digest'],
            'receipt sealed complete reviewed successor', successor['operation_id'])
    # Recheck selected immutable semantic sources. terminal_valid proves the
    # current formal Task projections; later legitimately published definitions
    # must not be compared forever with this historical operation's snapshot.
    candidates = {row['path']: _owner.projection.serialized(row['after_payload']) for row in successor['frozen']['targets']}
    _owner.records.validate_compensation_sources(successor['frozen'], candidates=candidates, root=root,
        task_join=_owner.adoption._task_context(_owner.adoption.Snapshot(root)), verify_tasks=False)
