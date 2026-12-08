"""Commit recovery authority."""

from __future__ import annotations


def _verify_recovery_intent_or_authority(_owner, root, envelope, intent, review):
    if intent is not None:
        if _owner._is_task_compilation(envelope):
            import _b_route_task_compilation as task_compilation
            task_compilation.verify_saved(root, envelope)
        elif _owner._is_chapter4_binding(envelope):
            import _b_route_chapter4_binding as chapter4_binding
            chapter4_binding.verify_saved(root, envelope)
        elif _owner._is_stage5_obligations(envelope):
            import _b_route_stage5_obligations as stage5_obligations
            stage5_obligations.verify_saved(root, envelope)
        elif _owner._is_policy_switch(envelope):
            default_switch = _owner._load_default_switch()
            default_switch.verify_saved(root, envelope)
        elif _owner._is_a_revocation(envelope):
            a_revocation = _owner._load_a_revocation()
            a_revocation.verify_saved(root, envelope)
        else:
            review.verify_saved(root, envelope['frozen']['request'])
        published = _owner._publication_proven(root, envelope, intent)
        _owner._verify_observations(root, envelope, intent, published=published)
        receipt = _owner._read(root, _owner._receipt_path(envelope), optional=True)
        _owner._require(receipt in (None, _owner.projection.serialized(intent['receipt'])),
                 'unchanged immutable recovery receipt', _owner._receipt_path(envelope))
    else:
        published = False
        if _owner._is_chapter4_binding(envelope):
            pub_sync_map = {entry['path']: entry for entry in envelope['frozen']['refinement']['public_sync_entries']}
        elif _owner._is_stage5_obligations(envelope):
            pub_sync_map = {entry['path']: entry for entry in envelope['frozen']['binding_meta']['public_sync_entries']}
        else:
            pub_sync_map = {}
        for ref in envelope['frozen']['authority_refs']:
            if ref['path'] in pub_sync_map:
                entry = pub_sync_map[ref['path']]
                cur_sha = _owner._digest(_owner._read(root, ref['path'], optional=True))
                _owner._require(cur_sha in (entry['before_sha256'], entry['after_sha256']),
                         {'before': entry['before_sha256'], 'after': entry['after_sha256']},
                         cur_sha, _owner.codec.ReasonCode.INPUT_STALE)
            else:
                raw_auth = _owner._read(root, ref['path'], optional=ref['path'].startswith('logs/'))
                if not (ref['path'].startswith('logs/') and raw_auth is None):
                    _owner._require(_owner._digest(raw_auth) == ref['raw_digest'],
                             'unchanged original authority before initial admission', ref['path'], _owner.codec.ReasonCode.INPUT_STALE)
    return published


def _observe_recovery_target_stage(_owner, root, envelope, intent, operation_id, published, resume_ref):
    sealed = _owner._sealed_targets(intent) if (intent is not None and _owner._has_projection_targets(envelope)) else None
    targets = [_owner._classify_target(root, row, sealed=sealed) for row in envelope['frozen']['targets']]
    before = sum(row['state'] == 'before' for row in targets)
    if intent is None:
        untouched = all(
            t['state'] == 'before' or t['actual_raw_digest'] == row['before_raw_digest']
            for t, row in zip(targets, envelope['frozen']['targets'])
        )
        _owner._require(untouched, 'original before targets without durable intent', operation_id)
        physical, next_stage = 'untouched', 'apply'
        if (
            (_owner._is_chapter4_binding(envelope) and envelope['frozen']['refinement']['has_public_changes'])
            or (_owner._is_stage5_obligations(envelope) and envelope['frozen']['binding_meta']['has_public_changes'])
        ):
            if _owner._is_chapter4_binding(envelope):
                import _b_route_chapter4_binding as pub_owner
                pub_entries = envelope['frozen']['refinement']['public_sync_entries']
            else:
                import _b_route_stage5_obligations as pub_owner
                pub_entries = envelope['frozen']['binding_meta']['public_sync_entries']
            pub_j = pub_owner.validate_public_sync_local(root, envelope)
            pub_j_rel, pub_p_rel = pub_owner.public_sync_paths(operation_id)
            has_pub_p = _owner._read(root, pub_p_rel, optional=True) is not None
            pub_after = 0
            pub_moved = 0
            for entry in pub_entries:
                cur_sha = _owner._digest(_owner._read(root, entry['path'], optional=True))
                _owner._require(cur_sha in (entry['before_sha256'], entry['after_sha256']),
                         {'before': entry['before_sha256'], 'after': entry['after_sha256']},
                         cur_sha, _owner.codec.ReasonCode.CONFLICT)
                if cur_sha == entry['after_sha256']:
                    pub_after += 1
                    if entry['before_sha256'] != entry['after_sha256']:
                        pub_moved += 1
            if pub_j is not None or has_pub_p or pub_moved > 0:
                resume_ref = (
                    pub_j_rel if pub_j is not None
                    else (pub_p_rel if has_pub_p else _owner.journal._operation_ref(operation_id))
                )
                if pub_after == len(pub_entries) and pub_j is not None and pub_j['phase'] == 'applied':
                    physical = 'public_sync_applied_pre_commit'
                else:
                    physical = 'public_sync_partial'
    elif published:
        _owner._require(before == 0, 'all published targets still after', operation_id)
        physical, next_stage = 'published_pending_cleanup', 'publish'
    else:
        physical = 'partial' if 0 < before < len(targets) else ('untouched' if before else 'targets_after_unpublished')
        if intent['phase'] == 'intent' or before:
            _owner._require(intent['phase'] in ('intent', 'applied'),
                     'before target only in unapplied lifecycle', intent['phase'])
            next_stage = 'apply'
        elif intent['phase'] == 'applied':
            next_stage = 'verify'
        else:
            next_stage = 'publish'
    if envelope['state'] != 'reserved':
        next_stage = 'reserve'
    return physical, next_stage, targets, resume_ref
