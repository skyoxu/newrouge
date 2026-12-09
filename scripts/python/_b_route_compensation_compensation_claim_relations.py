"""Compensation claim relations."""

from __future__ import annotations

def require(_owner, condition, expected, actual, code):
    _owner.adoption.require(condition, expected, actual, code)


def is_request(_owner, request):
    return request.get('schema_version') == _owner.REQUEST


def relation_for(_owner, operation):
    return {'operation_id': operation['operation_id'], 'frozen_digest': operation['frozen_digest'],
        'request_raw_digest': operation['request_raw_digest'],
        'effects_digest': _owner.codec.canonical_digest(operation['frozen']['targets'])}


def validate_relation(_owner, frozen, inventory):
    """Check exact original claim and full old scope, without active recursion."""
    _owner.journal._operation_schema(frozen, 'Frozen')
    request = frozen['request']
    _owner.require(_owner.is_request(request) and frozen['producer'] == 'compensation', 'explicit v2 producer', request)
    relation = request['compensates']
    _owner.require(request['operation_id'] != relation['operation_id'], 'new compensation ID', request['operation_id'])
    original = next((row for row in inventory if row['operation_id'] == relation['operation_id']), None)
    _owner.require(original is not None and relation == _owner.relation_for(original),
            'exact original ID/raw request/frozen/effects', relation, _owner.codec.ReasonCode.INPUT_STALE)
    _owner.require(frozen['compensation']['relation'] == relation
            and frozen['compensation']['old_scope_ids'] == original['frozen']['scope_ids']
            and set(original['frozen']['scope_ids']) <= set(frozen['scope_ids'])
            and set(frozen['compensation']['current_scope_ids']) <= set(frozen['scope_ids']),
            'reviewed complete old/current/new scope union', request['operation_id'])
    return original


def _authorized_claim(_owner, root, operation_id, frozen):
    """Only the independently reviewed exact relation may join one old claim."""
    _owner.require(operation_id == frozen['request']['operation_id'], 'same compensation owner', operation_id)
    inventory = _owner.journal.operation_inventory(root)
    original = _owner.validate_relation(frozen, inventory)
    subject, support = _owner.review.verify_saved(root, frozen['request'])
    expected = _owner.deepcopy(subject['preview'])
    expected['request'] = _owner.deepcopy(frozen['request'])
    expected['authority_refs'] = sorted([*expected['authority_refs'], *support], key=lambda row: row['path'])
    _owner.require(_owner.codec.canonical_digest(expected) == _owner.codec.canonical_digest(frozen),
            'exact reviewed compensation, support and current-before', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
    for row in inventory:
        if row['schema_version'] == _owner.journal.COMPENSATION_SCHEMA and row['operation_id'] != operation_id:
            _owner.require(row['frozen']['request']['compensates']['operation_id'] != original['operation_id'],
                    'one durable successor for the original claim', original['operation_id'])
    return original, subject, inventory


def authorize_claim(_owner, root, operation_id, frozen):
    """Preserve the original direct-claim API; no global terminal is changed."""
    return _owner._authorized_claim(root, operation_id, frozen)[0]['operation_id']
