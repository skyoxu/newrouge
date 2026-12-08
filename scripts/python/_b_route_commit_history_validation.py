"""Commit history validation."""

from __future__ import annotations


def _publication_proven(_owner, root, envelope, intent, *, graph, historical):
    """Prove publication lineage; only completed history omits current freshness."""
    if intent is None or intent['phase'] not in ('publishing', 'published', 'complete'):
        return False
    current = _owner._read(root, _owner.records.CATALOG_PATH, optional=True) if graph is None else graph['catalog_raw']
    if current is None:
        return False
    receipt_raw = (_owner._read(root, _owner._receipt_path(envelope)) if graph is None else graph['local_bytes'][_owner._receipt_path(envelope)])
    _owner._require(receipt_raw == _owner._serialized_receipt_cached(envelope['operation_id'], envelope['frozen_digest'], intent['receipt']),
             'unchanged published receipt', envelope['operation_id'])
    if not _owner._lineage_proven(root, envelope, intent, current, graph=graph):
        return False
    try:
        if historical:
            extra = _owner._inflight_governance_before(root, envelope, current, graph=graph)
            _owner.records._publication_history(root, catalog_raw=current,
                receipt_ref=_owner.projection.reference(_owner._receipt_path(envelope), receipt_raw),
                extra_candidates=extra)
        else:
            _owner.records.published_bundle(root, catalog_raw=current,
                scope_ids=envelope['frozen']['scope_ids'], task_join=_owner._task_join(root))
    except _owner.codec.CodecError:
        # Missing or damaged formal evidence proves no terminal. Current
        # consumption also retains its independent freshness requirement.
        return False
    _owner._require(_owner._read(root, _owner.records.CATALOG_PATH) == current,
             'same catalog throughout terminal proof', _owner.records.CATALOG_PATH, _owner.codec.ReasonCode.INPUT_STALE)
    return True


def _lineage_proven(_owner, root, envelope, intent, current, *, graph):
    """Exact saved publication ancestry; not current-state admission."""
    # A complete phase plus an unrelated valid current chain cannot prove this
    # operation was ever published. Follow only saved publication
    # images back from the actual catalog. This also retains terminal history
    # after later legitimate revisions replace this operation's scope heads.
    required = intent['catalog_after_digest']
    observed = {_owner._digest(current)}
    publications = []
    inventory = _owner.journal.operation_inventory(root) if graph is None else graph['operations']
    for item in inventory:
        saved = _owner.validate_local(root, item) if graph is None else graph['intents'][item['operation_id']]
        if saved is None or saved['phase'] not in ('publishing', 'published', 'complete'):
            continue
        # A successor's pending cleanup still blocks its own operation. Its
        # catalog can nevertheless prove an older operation's publication;
        # otherwise that older claim would prevent the explicit cleanup.
        saved_receipt = (_owner._read(root, _owner._receipt_path(item), optional=True) if graph is None
                         else graph['local_bytes'][_owner._receipt_path(item)])
        if saved_receipt != _owner._serialized_receipt_cached(item['operation_id'], item['frozen_digest'], saved['receipt']):
            continue
        publications.append((saved['catalog_after_digest'], _owner._digest(_owner._decode(saved['publication_base']))))
    while required not in observed:
        expanded = observed | {before for after, before in publications if after in observed}
        if expanded == observed:
            return False
        observed = expanded
    return True


def terminal_valid(_owner, root, envelope, intent, *, graph):
    """Prove completed publication history, independently of current consumption."""
    intent = _owner.validate_local(root, envelope) if intent is None else intent
    pending_rel = _owner._paths(envelope['operation_id'])[1]
    pending = (graph['local_bytes'].get(pending_rel)
               if graph is not None and 'local_bytes' in graph
               else _owner._read(root, pending_rel, optional=True))
    pub_sync_ok = True
    if _owner._is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        pub_sync_ok = chapter4_binding.public_sync_terminal_ok(root, envelope, graph=graph)
    elif _owner._is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        pub_sync_ok = stage5_obligations.public_sync_terminal_ok(root, envelope, graph=graph)
    return (intent is not None and intent['phase'] == 'complete'
        and pending is None
        and pub_sync_ok
        and _owner._publication_proven(root, envelope, intent, graph=graph, historical=True))
