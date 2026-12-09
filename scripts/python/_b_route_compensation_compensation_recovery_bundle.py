"""Compensation recovery bundle."""

from __future__ import annotations

def _verify_pending_compensation_reviewed_bundle(
    _owner, subject, root, operation_id, frozen, current, intent, commit,
):
    _owner.verify_observations(root, current, intent, facts=commit._VerifiedFacts(),
                        published=commit._publication_proven(root, current, intent))
    catalog_raw = commit._decode(intent['catalog_before'])
    current_files = subject.get('current_files')
    _owner.require(type(current_files) is dict, 'exact independently reviewed current files', operation_id,
            _owner.codec.ReasonCode.INPUT_STALE)
    cat_enc = current_files.get(_owner.records.CATALOG_PATH)
    _owner.require(type(cat_enc) is str
            and catalog_raw is not None
            and _owner.codec.raw_digest(catalog_raw) == frozen['compensation']['current_catalog_digest']
            and _owner.base64.b64decode(cat_enc, validate=True) == catalog_raw,
            'exact independently reviewed catalog-before anchor', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
    candidates = {_owner.records.CATALOG_PATH: catalog_raw}
    for target in frozen['targets']:
        before = commit._decode(intent['before_files'][target['path']])
        if before is not None:
            enc = current_files.get(target['path'])
            _owner.require(type(enc) is str
                    and _owner.codec.raw_digest(before) == target['before_raw_digest']
                    and _owner.base64.b64decode(enc, validate=True) == before,
                    'reviewed before image only for this exact owned target', target['path'],
                    _owner.codec.ReasonCode.INPUT_STALE)
            candidates[target['path']] = before
    # This is a read-only historical view, not publication of these bytes and
    # not permission to accept an arbitrary unreadable current catalog.
    bundle = _owner.records._PublishedBundle(candidates, root, _owner.records.CATALOG_PATH, None,
        _owner.adoption._task_context(_owner.adoption.Snapshot(root)))
    catalog = bundle.load(_owner.records.CATALOG_PATH)
    bundle.select(catalog, frozen['compensation']['current_scope_ids'])
    bundle.expand()
    bundle.relationships(catalog)
    bundle.bytes.stable()
    _owner.require(bundle.selected_scopes == frozen['compensation']['current_scope_ids']
            and _owner.codec.canonical_digest(bundle.semantic_frame) == frozen['compensation']['current_frame_digest'],
            'complete same reviewed formal scope/frame', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
    return catalog_raw
