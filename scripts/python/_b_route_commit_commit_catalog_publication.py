"""Commit commit catalog publication."""

from __future__ import annotations


def _publish_frozen_catalog(_owner, root, envelope, intent, stage, publication_base, catalog_raw):
    _owner._require(stage == 'publish', 'known commit stage', stage)
    _owner._verify_observations(root, envelope, intent)
    actual = _owner._read(root, _owner.records.CATALOG_PATH, optional=True)
    _owner._require(actual in (publication_base, catalog_raw), 'publication snapshot or exact owned catalog image', _owner.records.CATALOG_PATH)
    if intent['phase'] == 'verified':
        intent = _owner._save(root, intent, 'publishing')
    _owner._checkpoint('catalog_intent_durable')
    if actual != catalog_raw:
        _owner._require(intent['phase'] in ('applied', 'verified', 'publishing'),
                 'unpublished phase before catalog replacement', intent['phase'])
        _owner._verify_observations(root, envelope, intent)
        _owner._require(_owner._read(root, _owner.records.CATALOG_PATH, optional=True) == publication_base,
                 'unchanged catalog at publication boundary', _owner.records.CATALOG_PATH)
        _owner._write(root, _owner.records.CATALOG_PATH, catalog_raw)
    _owner._checkpoint('catalog_replaced')
    _owner.records.published_bundle(root, catalog_raw=catalog_raw, task_join=_owner._task_join(root))
    _owner._require(_owner._read(root, _owner.records.CATALOG_PATH) == catalog_raw, 'same catalog after formal chain verification', _owner.records.CATALOG_PATH)
    if _owner.PHASES.index(intent['phase']) < _owner.PHASES.index('published'):
        intent = _owner._save(root, intent, 'published')
    _owner._checkpoint('published_durable')
    intent = _owner._save(root, intent, 'complete')
    _owner._checkpoint('before_pending_cleanup')
    _owner._cleanup_marker(root, envelope)
    if _owner._is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        chapter4_binding.finalize_public_sync_cleanup(root, envelope)
    elif _owner._is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        stage5_obligations.finalize_public_sync_cleanup(root, envelope)
    _owner._require(_owner.terminal_valid(root, envelope), 'complete published terminal proof', envelope['operation_id'])
    return _owner._result(envelope, intent, published=True)
