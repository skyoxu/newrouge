"""Commit commit receipt freeze."""

from __future__ import annotations


def _freeze_commit_receipt_and_catalog(_owner, root, envelope, intent, sealed):
    _owner._require(intent['phase'] in ('applied', 'verified', 'publishing', 'published', 'complete'),
             'all targets applied before verification/publication', intent['phase'], _owner.codec.ReasonCode.UNPUBLISHED)
    for target in envelope['frozen']['targets']:
        _owner._require(_owner._classify_target(root, target, sealed=sealed)['state'] == 'after', 'all exact after images', target['path'])
    candidates = _owner._candidates(root, envelope, before_files=intent['before_files'])
    current_catalog = _owner._read(root, _owner.records.CATALOG_PATH, optional=True)
    already_published = (intent['catalog_after'] is not None
                         and (current_catalog == _owner._decode(intent['catalog_after'])
                              or _owner._publication_proven(root, envelope, intent)))
    publication_base = _owner._decode(intent['publication_base']) if already_published else current_catalog
    if publication_base is not None:
        candidates[_owner.records.CATALOG_PATH] = publication_base
    catalog = _owner.projection.catalog_for_receipt(current_catalog=publication_base,
        receipt=intent['receipt'], candidates=candidates, task_join=_owner._task_join(root), root=root, frozen=envelope['frozen'])
    catalog_raw = _owner.projection.serialized(catalog)
    if intent['catalog_after'] is not None and _owner._decode(intent['catalog_after']) != catalog_raw:
        _owner._require(not already_published and _owner.PHASES.index(intent['phase']) <= _owner.PHASES.index('publishing'),
                 'never replace an already-published intent', envelope['operation_id'])
        history = [*intent['catalog_attempts'], {'base': intent['publication_base'], 'after': intent['catalog_after']}]
        intent = _owner._save(root, intent, publication_base=_owner._encode(publication_base),
                       catalog_after=_owner._encode(catalog_raw), catalog_attempts=history)
    receipt_raw = _owner.projection.serialized(intent['receipt'])
    receipt_before = _owner._read(root, _owner._receipt_path(envelope), optional=True)
    _owner._require(receipt_before in (None, receipt_raw), 'immutable receipt path', _owner._receipt_path(envelope))
    if receipt_before is None:
        _owner._verify_observations(root, envelope, intent)
        _owner._write(root, _owner._receipt_path(envelope), receipt_raw)
    _owner._checkpoint('receipt_durable')
    if intent['phase'] in ('applied', 'verified'):
        intent = _owner._save(root, intent, 'verified', publication_base=_owner._encode(publication_base), catalog_after=_owner._encode(catalog_raw))
    _owner._checkpoint('verified_durable')
    return intent, publication_base, catalog_raw
