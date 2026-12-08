"""Commit commit initial admission."""

from __future__ import annotations


def _run_initial_commit_stage(_owner, root, envelope, operation_id, stage):
    _owner._require(stage == 'apply', 'apply creates initial durable intent', stage, _owner.codec.ReasonCode.UNPUBLISHED)
    if _owner._is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        with _owner.business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id):
            if envelope['frozen']['refinement']['has_public_changes']:
                chapter4_binding.apply_public_sync(root, operation_id=operation_id, _lease_held=True)
            with chapter4_binding.commit_context(
                root, operation_id=operation_id, _held_scopes=set(envelope['frozen']['scope_ids'])
            ) as (snapshot, checked):
                _owner._require(checked == envelope, 'same reserved operation', operation_id)
                intent = _owner._initial(root, envelope, snapshot)
                return _owner._step(root, envelope, intent, stage)
    if _owner._is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        with _owner.business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id):
            if envelope['frozen']['binding_meta']['has_public_changes']:
                stage5_obligations.apply_public_sync(root, operation_id=operation_id, _lease_held=True)
            with stage5_obligations.commit_context(
                root, operation_id=operation_id, _held_scopes=set(envelope['frozen']['scope_ids'])
            ) as (snapshot, checked):
                _owner._require(checked == envelope, 'same reserved operation', operation_id)
                intent = _owner._initial(root, envelope, snapshot)
                return _owner._step(root, envelope, intent, stage)
    if _owner._is_policy_switch(envelope):
        default_switch = _owner._load_default_switch()
        ctx = default_switch.commit_context(root, operation_id=operation_id)
    elif _owner._is_a_revocation(envelope):
        a_revocation = _owner._load_a_revocation()
        ctx = a_revocation.commit_context(root, operation_id=operation_id)
    elif _owner._is_task_compilation(envelope):
        import _b_route_task_compilation as task_compilation
        ctx = task_compilation.commit_context(root, operation_id=operation_id)
    else:
        import _b_route_adoption as adoption
        ctx = adoption.commit_context(root, operation_id=operation_id)
    with ctx as (snapshot, checked):
        _owner._require(checked == envelope, 'same reserved operation', operation_id)
        with _owner.business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id,
                compensation_frozen=envelope['frozen'] if envelope['schema_version'] == _owner.journal.COMPENSATION_SCHEMA else None):
            intent = _owner._initial(root, envelope, snapshot)
            return _owner._step(root, envelope, intent, stage)


def _run_existing_commit_stage(_owner, root, envelope, intent, operation_id, stage):
    pub_unfinished = False
    if _owner._is_chapter4_binding(envelope):
        import _b_route_chapter4_binding as chapter4_binding
        pub_unfinished = not chapter4_binding.public_sync_terminal_ok(root, envelope)
    elif _owner._is_stage5_obligations(envelope):
        import _b_route_stage5_obligations as stage5_obligations
        pub_unfinished = not stage5_obligations.public_sync_terminal_ok(root, envelope)
    unfinished = (intent['phase'] != 'complete'
                  or _owner._read(root, _owner._paths(operation_id)[1], optional=True) is not None
                  or pub_unfinished)
    if unfinished:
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
            import _b_route_adoption_review as review
            review.verify_saved(root, envelope['frozen']['request'])
    with _owner._original_activity(root, envelope) if unfinished else _owner.nullcontext():
        with _owner.business_guard(root, envelope['frozen']['scope_ids'], operation_id=operation_id,
                compensation_frozen=envelope['frozen'] if envelope['schema_version'] == _owner.journal.COMPENSATION_SCHEMA else None):
            _owner._verify_local(root, envelope, intent)
            return _owner._step(root, envelope, intent, stage)
