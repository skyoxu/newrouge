"""Commit initial intent."""

from __future__ import annotations


def _initial(_owner, root, envelope, snapshot):
    snapshot.verify()
    before = {row['path']: _owner._encode(_owner._read(root, row['path'], optional=True)) for row in envelope['frozen']['targets']}
    before[_owner.records.CATALOG_PATH] = _owner._encode(_owner._read(root, _owner.records.CATALOG_PATH, optional=True))
    if before[_owner.records.CATALOG_PATH] is not None:
        extra_pre_sync = None
        if _owner._is_chapter4_binding(envelope) and envelope['frozen']['refinement']['has_public_changes']:
            import _b_route_chapter4_binding as chapter4_binding
            pub_j = chapter4_binding.validate_public_sync_local(root, envelope)
            if pub_j is not None:
                extra_pre_sync = {
                    entry['path']: chapter4_binding._decode_b64(entry['before_base64'])
                    for entry in pub_j['entries']
                    if entry['before_base64'] is not None
                } or None
        elif _owner._is_stage5_obligations(envelope) and envelope['frozen']['binding_meta']['has_public_changes']:
            import _b_route_stage5_obligations as stage5_obligations
            pub_j = stage5_obligations.validate_public_sync_local(root, envelope)
            if pub_j is not None:
                extra_pre_sync = {
                    entry['path']: stage5_obligations._decode_b64(entry['before_base64'])
                    for entry in pub_j['entries']
                    if entry['before_base64'] is not None
                } or None
        _owner.records.published_bundle(root, catalog_raw=_owner._decode(before[_owner.records.CATALOG_PATH]),
                                 task_join=_owner._task_join(root), extra_candidates=extra_pre_sync)
    overrides = _owner._target_overrides(envelope, before) if _owner._has_projection_targets(envelope) else None
    receipt = _owner._draft(root, envelope, _owner._decode(before[_owner.records.CATALOG_PATH]), before_files=before, target_overrides=overrides)
    origins_before = None
    if before[_owner.records.CATALOG_PATH] is not None:
        original_catalog = _owner.codec.strict_json_loads(_owner._decode(before[_owner.records.CATALOG_PATH]))
        origins_before = _owner._encode(_owner._read(root, original_catalog['origins_ref']['path']))
    candidates = _owner._candidates(root, envelope, before_files=before)
    if before[_owner.records.CATALOG_PATH] is not None:
        candidates[_owner.records.CATALOG_PATH] = _owner._decode(before[_owner.records.CATALOG_PATH])
    # Validate the complete future bundle while all originals are still intact;
    # verify later repeats it against the actually written targets.
    _owner.projection.catalog_for_receipt(current_catalog=_owner._decode(before[_owner.records.CATALOG_PATH]),
        receipt=receipt, candidates=candidates, task_join=_owner._target_task_join(root, envelope, before), root=root, frozen=envelope['frozen'])
    files, directories, trees = _owner._observations(root, snapshot)
    import _b_route_adoption_review as review
    value = _owner._seal({'schema_version': _owner.SCHEMA, 'operation_id': envelope['operation_id'],
        'frozen_digest': envelope['frozen_digest'], 'policy_identity': review.policy_identity(),
        'phase': 'intent', 'before_files': before, 'files': files, 'directories': directories, 'trees': trees,
        'receipt': receipt, 'catalog_before': before[_owner.records.CATALOG_PATH], 'catalog_after': None,
        'origins_before': origins_before,
        'publication_base': before[_owner.records.CATALOG_PATH], 'catalog_attempts': [], 'catalog_after_digest': None,
        'catalog_frame': _owner._catalog_frame(root, envelope, _owner._decode(before[_owner.records.CATALOG_PATH]), before)})
    _owner._verify_observations(root, envelope, value, initial=True)
    marker = {'schema_version': _owner.SCHEMA + '.pending', 'operation_id': envelope['operation_id'],
              'frozen_digest': envelope['frozen_digest']}
    _owner._write(root, _owner._paths(envelope['operation_id'])[1], _owner.projection.serialized(marker))
    _owner._checkpoint('pending_durable')
    value = _owner._save(root, value)
    _owner._checkpoint('intent_durable')
    return value
