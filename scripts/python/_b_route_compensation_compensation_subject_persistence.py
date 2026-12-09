"""Compensation subject persistence."""

from __future__ import annotations

def make_subject(_owner, snapshot, request, frozen):
    old = _owner.journal.read_operation(snapshot.root, operation_id=request['compensates']['operation_id'])
    from _b_route_qualified_compensation_dispatch import for_snapshot
    qualified=for_snapshot(snapshot,original=old)
    QUALIFIED_SUBJECT=qualified.SUBJECT
    is_qualified = qualified.family_for_snapshot(snapshot)
    if is_qualified:
        current_files, private_files = qualified.capture_files(snapshot, original=old)
    else:
        current_files = {name: _owner.base64.b64encode(snapshot.read(name)).decode('ascii')
                         for name, digest in list(snapshot.files.items()) if digest is not None}
    value = {'schema_version': QUALIFIED_SUBJECT if is_qualified else _owner.SUBJECT,
        'producer': 'compensation', 'operation_id': request['operation_id'],
        'request': _owner.review.request_body(request), 'preview': _owner.deepcopy(frozen), 'policy_identity': _owner.review.policy_identity(),
        'original_operation': _owner.deepcopy(old), 'original_effects': _owner.deepcopy(old['frozen']['targets']),
        'current_files': current_files,
        'task_definitions': {str(key): item for key, item in snapshot.task_payloads.items()
                             if str(key) in frozen['allocations']['task_definitions']},
        'native_threads': snapshot.compensation_threads, 'native_turns': snapshot.compensation_turns}
    if is_qualified:
        value['private_files'] = private_files
    return value


def _persist_review(_owner, root, subject, artifacts):
    operation_id = subject['operation_id']
    home = _owner.review.location(operation_id)
    for name, data in artifacts.items():
        _owner.review.write_once(root, home + '/' + name, data)
    value = {'status': 'review_prepared', 'operation_id': operation_id, 'subject_ref': home + '/subject.json',
        'subject_digest': _owner.codec.canonical_digest(subject), 'workspace': home + '/w',
        'machine_preservation': None, 'semantic_execution_required': True, 'model_dispatched': False,
        'runner_command': _owner.review.runner_command(root, operation_id),
        'required_environment': _owner.review._review_required_environment(root),
        'execution_capture_ref': home + '/execution.json', **_owner.FLAGS}

    from _b_route_qualified_compensation_dispatch import for_subject
    qualified=for_subject(subject)
    QSUBJECT,QDELIVERY,QCLAIM=qualified.SUBJECT,qualified.DELIVERY,qualified.CLAIM
    if subject['schema_version'] == QSUBJECT:
        value.update(subject_schema=QSUBJECT, review_delivery=QDELIVERY, review_claim=QCLAIM)
    return value
