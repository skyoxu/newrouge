"""Commit boundary facts."""

from __future__ import annotations

from pathlib import Path


def _validated_policy_facts(_owner, intent, facts):
    """Use the original policy owner's digest and its same-read resource pins."""
    import _b_route_adoption_review as review
    identity, files = review.policy_observations()
    _owner._require(identity == intent['policy_identity'], 'same reviewed current rules',
             'policy changed', _owner.codec.ReasonCode.INPUT_STALE)
    for name, digest in files.items():
        facts.file(name, digest)


def _validated_local_facts(_owner, root, envelope, intent, facts, *, initial):
    """Validate and pin operation/index and owned metadata before WRITER."""
    inventory = _owner.journal.operation_inventory(root)
    operation_ref = _owner.journal._operation_ref(envelope['operation_id'])
    operation_raw = _owner._read(root, operation_ref)
    _owner._require(_owner.codec.strict_json_loads(operation_raw) == envelope,
             'same original operation at validation boundary', operation_ref, _owner.codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / operation_ref), _owner.codec.raw_digest(operation_raw))
    index_ref = _owner.journal.OPERATION_STORE + '/pending.json'
    index_raw = _owner._read(root, index_ref)
    index = _owner.codec.strict_json_loads(index_raw)
    _owner.journal._operation_schema(index, 'Pending')
    expected_index = {'schema_version': _owner.journal.PENDING_SCHEMA,
                      'operations': [_owner.journal._operation_index_row(row) for row in inventory]}
    _owner._require(index == expected_index, 'same complete validated operation/index pair', index_ref,
             _owner.codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / index_ref), _owner.codec.raw_digest(index_raw))
    intent_ref, marker_ref = _owner._paths(envelope['operation_id'])
    current_intent = _owner._read(root, intent_ref, optional=True)
    _owner._require((current_intent is None if initial else
              current_intent is not None and _owner.codec.strict_json_loads(current_intent) == intent),
             'original validated intent or initial absence', intent_ref, _owner.codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / intent_ref), _owner._digest(current_intent))
    marker = _owner._read(root, marker_ref, optional=True)
    expected_marker = {'schema_version': _owner.SCHEMA + '.pending', 'operation_id': envelope['operation_id'],
                       'frozen_digest': envelope['frozen_digest']}
    _owner._require(marker is None or _owner.codec.strict_json_loads(marker) == expected_marker,
             'exact owned pending marker or original absence', marker_ref, _owner.codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / marker_ref), _owner._digest(marker))
    receipt = _owner._read(root, _owner._receipt_path(envelope), optional=True)
    _owner._require(receipt is None or receipt == _owner.projection.serialized(intent['receipt']),
             'immutable validated receipt or original absence', _owner._receipt_path(envelope), _owner.codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / _owner._receipt_path(envelope)), _owner._digest(receipt))


def _capture_boundary(_owner, root, envelope, intent, verified):
    """Install already validated reads; never promote a new current value.

    A foreign catalog advance fails stale at the short boundary. The next
    explicit call recomputes the projection after releasing global protection.
    """
    facts = dict(verified.files)
    directories = _owner.deepcopy(verified.directories)
    trees = _owner.deepcopy(verified.trees)
    def compare():
        from _b_route_frozen_native_reader import _safe
        for name, expected in facts.items():
            path = _safe(Path(name), missing=True)
            actual = _owner._digest(path.read_bytes() if path.is_file() else None)
            _owner._require(actual == expected, expected, {'path': name, 'raw_digest': actual}, _owner.codec.ReasonCode.INPUT_STALE)
        for name, expected in directories.items():
            path = _safe(Path(name), directory=True)
            _owner._require({item.name for item in path.iterdir()} == expected,
                     'same validated directory members', name, _owner.codec.ReasonCode.INPUT_STALE)
        for name, expected in trees.items():
            path = _owner.journal._operation_path(root, name)
            actual = set()
            if path.exists():
                for child in path.rglob('*'):
                    _owner.journal._operation_no_reparse(child)
                    if child.is_file():
                        actual.add(child.relative_to(root).as_posix())
            _owner._require(actual == expected, 'same validated tree members', name, _owner.codec.ReasonCode.INPUT_STALE)
    compare.facts = facts
    compare.directories = directories
    compare.trees = trees
    _owner._BOUNDARY.set(compare)
