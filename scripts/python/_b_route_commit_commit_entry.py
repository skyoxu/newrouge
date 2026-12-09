"""Commit commit entry."""

from __future__ import annotations

from pathlib import Path
import _b_route_commit_commit_catalog_publication as _commit_catalog_publication
import _b_route_commit_commit_initial_admission as _commit_initial_admission
import _b_route_commit_commit_receipt_freeze as _commit_receipt_freeze


def _result(_owner, envelope, intent, *, published, noop):
    return {'operation_id': envelope['operation_id'], 'state': intent['phase'],
        'scope_ids': envelope['frozen']['scope_ids'], 'frozen_digest': envelope['frozen_digest'],
        'resume_ref': _owner._paths(envelope['operation_id'])[0], 'published': published, 'noop': noop,
        'formal_adoption': published, 'diagnostics': [], **_owner.FLAGS}


def _original_activity(_owner, root, envelope):
    """Keep unfinished authority stable against original managed producers.

    Reuse the native activity/coordinator owners in their existing order. This
    acquires no new mutex and does not execute a verifier or dispatch work.
    """
    if envelope['schema_version'] in (_owner.journal.COMPENSATION_SCHEMA, _owner.journal.TASK_COMPILATION_SCHEMA, _owner.journal.CHAPTER4_BINDING_SCHEMA, _owner.journal.STAGE5_OBLIGATIONS_SCHEMA, _owner.journal.POLICY_SWITCH_SCHEMA, _owner.journal.A_REVOCATION_SCHEMA):
        yield
        return
    from _b_route_planning_runtime import run_location
    from _mvg_capability_recovery import operation_lock
    from _mvg_capability_checkpoint import coordinator_lock
    material = envelope['frozen']['request']['material']
    if 'origin_profile' in material:
        from _b_route_qualified_origin import activity
        with activity(material['origin_profile']):
            yield
        return
    run = run_location(root, material['planner'], material['run_id'])
    state = _owner.codec.strict_json_loads(_owner._read(root, (run / 'run.json').relative_to(root).as_posix()))
    store = root / 'logs/ci/mvg-recovery'
    _owner._require(type(state) is dict and type(state.get('recovery')) is dict
             and type(state['recovery'].get('store')) is str
             and Path(state['recovery']['store']).resolve() == store.resolve(), 'original local recovery owner', material['run_id'])
    with operation_lock(root, state), coordinator_lock(run):
        yield


def _step(_owner, root, envelope, intent, stage):
    if intent['phase'] == 'complete' and _owner.terminal_valid(root, envelope, intent):
        current = _owner._read(root, _owner.records.CATALOG_PATH)
        import _b_route_adoption as adoption
        tasks = adoption.Snapshot(root)
        joined = adoption._task_context(tasks)
        _owner.records.published_bundle(root, catalog_raw=current,
            scope_ids=envelope['frozen']['scope_ids'], task_join=joined)
        tasks.verify()
        _owner._require(_owner._read(root, _owner.records.CATALOG_PATH) == current,
                 'same catalog throughout current terminal no-op', _owner.records.CATALOG_PATH,
                 _owner.codec.ReasonCode.INPUT_STALE)
        return _owner._result(envelope, intent, published=True, noop=True)
    if intent['phase'] in ('published', 'complete'):
        _owner._require(stage == 'publish', 'explicit publish to finish pending cleanup', 'pending terminal cleanup', _owner.codec.ReasonCode.PENDING)
    sealed = _owner._sealed_targets(intent) if _owner._has_projection_targets(envelope) else None
    if stage == 'publish' and _owner._publication_proven(root, envelope, intent):
        _owner._verify_observations(root, envelope, intent, published=True)
        for target in envelope['frozen']['targets']:
            _owner._require(_owner._classify_target(root, target, sealed=sealed)['state'] == 'after',
                     'actual published after targets before cleanup', target['path'])
        if _owner.PHASES.index(intent['phase']) < _owner.PHASES.index('published'):
            intent = _owner._save(root, intent, 'published')
        _owner._checkpoint('published_durable')
        if intent['phase'] != 'complete':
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
    _owner._verify_observations(root, envelope, intent)
    if stage == 'apply':
        _owner._require(intent['phase'] in ('intent', 'applied'), 'unpublished apply lifecycle', intent['phase'])
        for index, target in enumerate(envelope['frozen']['targets']):
            _owner._verify_observations(root, envelope, intent)
            if _owner._classify_target(root, target, sealed=sealed)['state'] == 'before':
                _owner._checkpoint('before_target:' + str(index))
                # Recheck after the fault seam and directly before the write.
                _owner._verify_observations(root, envelope, intent)
                if _owner._classify_target(root, target, sealed=sealed)['state'] == 'before':
                    _owner._write(root, target['path'], _owner._target_after_raw(envelope, target, before_files=intent['before_files']))
                _owner._checkpoint('after_target:' + str(index))
        intent = _owner._save(root, intent, 'applied')
        _owner._checkpoint('applied_durable')
        return _owner._result(envelope, intent)
    intent, publication_base, catalog_raw = _commit_receipt_freeze._freeze_commit_receipt_and_catalog(_owner, root, envelope, intent, sealed)
    if stage == 'verify':
        return _owner._result(envelope, intent)
    return _commit_catalog_publication._publish_frozen_catalog(_owner, root, envelope, intent, stage, publication_base, catalog_raw)


def execute(_owner, root, *, operation_id, stage):
    _owner._require(stage in ('apply', 'verify', 'publish'), 'apply|verify|publish', stage, _owner.codec.ReasonCode.INVALID_ARGUMENT)
    _owner.journal._operation_key(operation_id)
    root = Path(root).absolute()
    boundary_token = _owner._BOUNDARY.set(None)
    try:
        graph = _owner.journal.operation_state_graph(root)
        if operation_id in graph['resolved_by']:
            return _owner._resolved_result(operation_id, graph['resolved_by'][operation_id])
        envelope = _owner.journal.read_operation(root, operation_id=operation_id)
        _owner._require(envelope['state'] == 'reserved', 'original reserved operation', operation_id)
        intent = _owner.validate_local(root, envelope)
        if intent is None:
            return _commit_initial_admission._run_initial_commit_stage(_owner, root, envelope, operation_id, stage)
        return _commit_initial_admission._run_existing_commit_stage(_owner, root, envelope, intent, operation_id, stage)
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        _owner._fail('complete safe commit step; retained evidence', type(error).__name__,
              resume=_owner._paths(operation_id)[0])
    finally:
        _owner._BOUNDARY.reset(boundary_token)
