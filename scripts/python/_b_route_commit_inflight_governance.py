"""Commit inflight governance."""

from __future__ import annotations


def _inflight_governance_before(_owner, root, envelope, current, *, graph):
    """Allow an in-flight operation's exact applied mutable governance targets to keep prior terminals valid.

    Only when one validated reserved operation anchored at this exact
    catalog_before has already written its exact frozen policy/task-origins
    after-image (before replacing catalog.v1.json) may historical lineage
    validation read its exact before_files image. Any external edit or conflict
    fails closed.
    """
    inventory = _owner.journal.operation_inventory(root) if graph is None else graph['operations']
    if graph is not None:
        has_inflight = any(
            other['operation_id'] != envelope['operation_id']
            and other['state'] == 'reserved' and other['schema_version'] != _owner.journal.COMPENSATION_SCHEMA
            and (oi := graph['intents'].get(other['operation_id'])) is not None
            and oi['phase'] in ('intent', 'applied', 'verified', 'publishing')
            for other in inventory
        )
        if not has_inflight:
            return None
    substitutions = {}
    for gov_path in (_owner.records.BASE + 'policy.v1.json', _owner.records.BASE + 'task-origins.v1.json'):
        actual_gov = _owner._read(root, gov_path, optional=True)
        if actual_gov is None:
            continue
        actual_digest = _owner.codec.raw_digest(actual_gov)
        matches = []
        for other in inventory:
            other_id = other['operation_id']
            if other_id == envelope['operation_id']:
                continue
            if other['state'] != 'reserved' or other['schema_version'] == _owner.journal.COMPENSATION_SCHEMA:
                continue
            other_intent = _owner.validate_local(root, other) if graph is None else graph['intents'].get(other_id)
            if other_intent is None or other_intent['phase'] not in ('intent', 'applied', 'verified', 'publishing'):
                continue
            if _owner._decode(other_intent['catalog_before']) != current:
                continue
            target = next(
                (row for row in other['frozen']['targets']
                 if row['path'] == gov_path and row['verification_mode'] == 'immutable_bytes'),
                None,
            )
            if target is None or actual_digest != target['after_raw_digest']:
                continue
            before_gov = _owner._decode(other_intent['before_files'].get(gov_path))
            if before_gov is None or _owner.codec.raw_digest(before_gov) != target['before_raw_digest']:
                continue
            matches.append(before_gov)
        if len(matches) == 1:
            substitutions[gov_path] = matches[0]
    return substitutions or None
