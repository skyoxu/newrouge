"""Commit adoption subject proof."""

from __future__ import annotations


def _check_frozen_adoption_review_subject(_owner, root, envelope, intent, review):
    _owner._require(intent['policy_identity'] == review.policy_identity(), 'same reviewed current rules', 'policy changed', _owner.codec.ReasonCode.INPUT_STALE)
    # Full semantic/protocol replay belongs to execute/commit_context before
    # metadata acquisition. Here recheck the exact source-bound subject and
    # every frozen support byte at each side-effect boundary.
    subject = review.read_subject(root, envelope['operation_id'])
    reviewed = _owner.deepcopy(subject['preview'])
    reviewed['request'] = _owner.deepcopy(envelope['frozen']['request'])
    review_ref = envelope['frozen']['request'].get('host_review_ref')
    _owner._require(type(review_ref) is dict and type(review_ref.get('path')) is str,
             'valid host review reference', envelope['operation_id'])
    review_proof = _owner.codec.strict_json_loads(_owner._read(root, review_ref['path']))
    _owner._require(type(review_proof) is dict and type(review_proof.get('files')) is list,
             'valid host review proof', envelope['operation_id'])
    reviewed['authority_refs'] = sorted([*reviewed['authority_refs'], review_ref,
                                        *review_proof['files']], key=lambda row: row['path'])
    _owner._require(_owner.codec.canonical_digest(reviewed) == envelope['frozen_digest'],
             'exact independently reviewed frozen request and support closure',
             envelope['operation_id'], _owner.codec.ReasonCode.INPUT_STALE)
    affected = subject['affected_catalog']
    expected_frame = None
    if affected is not None:
        origins = _owner.codec.strict_json_loads(_owner._decode(intent['origins_before']))
        ids = {int(key) for key in subject['task_definitions']}
        expected_frame = {'policy_ref': affected['policy_ref'], 'heads': affected['scope_heads'],
            'owners': affected['definition_owners'], 'tasks': affected['task_index'],
            'origins': [row for row in origins['tasks'] if row['task_id'] in ids]}
    else:
        _owner._require(intent['catalog_before'] is None and intent['origins_before'] is None,
                 'genuinely absent original bootstrap catalog', envelope['operation_id'])
    original_frame = _owner._catalog_frame(root, envelope, _owner._decode(intent['catalog_before']), intent['before_files'],
                                   origins_raw=_owner._decode(intent['origins_before']))
    _owner._require(intent['catalog_frame'] == original_frame == expected_frame,
             'exact original independently reviewed affected catalog frame', envelope['operation_id'])
    required_files = {str(root / row['path']): row['raw_digest'] for row in envelope['frozen']['authority_refs']}
    required_files.update({str(root / name): expected for name, expected in
        subject['prepared']['inputs']['dependencies']['files'].items()})
    native = subject.get('native_capture')
    if native is not None:
        required_files.update(native['files'])
        _owner._require(all(intent['directories'].get(name) == members for name, members in native['directories'].items()),
                 'complete original reviewed native directory closure', envelope['operation_id'])
    _owner._require(all(name in intent['files'] and intent['files'][name] == expected
                 for name, expected in required_files.items()),
             'complete original reviewed source and authority closure', envelope['operation_id'])
    import _b_route_adoption as adoption
    current_tasks = adoption.Snapshot(root)
    adoption._task_context(current_tasks)
    _owner._require(all(current_tasks.task_payloads.get(int(key)) == value for key, value in subject['task_definitions'].items()),
             'unchanged related Task definitions and joined identities', envelope['operation_id'], _owner.codec.ReasonCode.INPUT_STALE)
