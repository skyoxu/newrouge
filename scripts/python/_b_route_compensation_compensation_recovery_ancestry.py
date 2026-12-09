"""Compensation recovery ancestry."""

from __future__ import annotations

def _admit_pending_compensation_ancestors(
    _owner, original, inventory, root, frozen, allowed, commit, catalog_raw,
):
    intents = {row['operation_id']: commit.validate_local(root, row) for row in inventory}
    publications = []
    for row in inventory:
        saved = intents[row['operation_id']]
        if saved is None or saved['phase'] not in ('publishing', 'published', 'complete'):
            continue
        receipt = commit._read(root, commit._receipt_path(row), optional=True)
        if receipt == _owner.projection.serialized(saved['receipt']):
            publications.append((saved['catalog_after_digest'],
                                 commit._digest(commit._decode(saved['publication_base']))))
    def published_ancestor(row):
        saved = intents[row['operation_id']]
        if (saved is None or saved['phase'] != 'complete'
                or commit._read(root, commit._paths(row['operation_id'])[1], optional=True) is not None):
            return False
        _owner.require(commit._read(root, commit._receipt_path(row), optional=True)
                == _owner.projection.serialized(saved['receipt']),
                'actual immutable published ancestor receipt', row['operation_id'])
        observed = {_owner.codec.raw_digest(catalog_raw)}
        while saved['catalog_after_digest'] not in observed:
            expanded = observed | {before for after, before in publications if after in observed}
            if expanded == observed:
                return False
            observed = expanded
        return True
    current = original
    seen = set()
    while True:
        identity = current['operation_id']
        _owner.require(identity not in seen, 'acyclic exact compensation ancestry', identity)
        seen.add(identity)
        _owner.require(set(current['frozen']['scope_ids']) <= set(frozen['scope_ids']),
                'ancestor scope wholly inside reviewed recovery scope', identity)
        published = published_ancestor(current)
        if published:
            allowed.add(identity)
        if current['schema_version'] != _owner.journal.COMPENSATION_SCHEMA:
            break
        parent = _owner.validate_relation(current['frozen'], inventory)
        if published:
            checked, ancestor_subject, again = _owner._authorized_claim(root, identity, current['frozen'])
            _owner.require(again == inventory and checked == parent
                    and ancestor_subject['original_operation'] == parent
                    and ancestor_subject['original_effects'] == parent['frozen']['targets'],
                    'published ancestor resolved this exact reviewed original claim', identity,
                    _owner.codec.ReasonCode.INPUT_STALE)
            allowed.add(parent['operation_id'])
        current = parent
    return frozenset(allowed)
