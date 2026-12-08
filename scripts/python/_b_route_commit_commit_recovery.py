"""Commit commit recovery."""

from __future__ import annotations

from pathlib import Path
import _b_route_commit_recovery_authority as _recovery_authority


def _verify_local(_owner, root, envelope, intent):
    _owner._require(_owner.journal.read_operation(root, operation_id=envelope['operation_id']) == envelope
             and _owner.validate_local(root, envelope) == intent, 'unchanged operation and intent under lease', envelope['operation_id'])


def _cleanup_marker(_owner, root, envelope):
    marker = _owner.journal._operation_path(root, _owner._paths(envelope['operation_id'])[1])
    expected = _owner.projection.serialized({'schema_version': _owner.SCHEMA + '.pending',
        'operation_id': envelope['operation_id'], 'frozen_digest': envelope['frozen_digest']})
    def check():
        boundary = _owner._BOUNDARY.get()
        if boundary is not None:
            boundary()
        _owner._require(not marker.exists() or marker.read_bytes() == expected,
                 'exact original marker before cleanup', _owner._paths(envelope['operation_id'])[1])
    with _owner.writer_boundary(root, recheck=check):
        if marker.exists():
            marker.unlink()


def inspect_recovery(_owner, root, *, operation_id):
    """Read physical facts without creating locks, repairing logs or granting apply.

    Full saved proof replay runs before short writer leases. Initial admission
    remains execute/apply's responsibility; inspection never fabricates one.
    """
    _owner.journal._operation_key(operation_id)
    root = Path(root).absolute()
    boundary_token = _owner._BOUNDARY.set(None)
    try:
        from _b_route_operation_scope import legacy_recovery_routes
        import _b_route_adoption_review as review
        routes = legacy_recovery_routes(root)
        graph = _owner.journal.operation_state_graph(root)
        if operation_id in graph['resolved_by']:
            return {**_owner._resolved_result(operation_id, graph['resolved_by'][operation_id]),
                'physical_state': 'resolved_by_compensation', 'next_stage': None,
                'legacy_routes': routes, 'target_states': []}
        envelope = _owner.journal.read_operation(root, operation_id=operation_id)
        intent = _owner.validate_local(root, envelope)
        catalog = _owner._read(root, _owner.records.CATALOG_PATH, optional=True)
        resume_ref = _owner._paths(operation_id)[0] if intent is not None else _owner.journal._operation_ref(operation_id)
        if _owner.terminal_valid(root, envelope, intent):
            physical, next_stage, targets = 'committed_noop', None, []
        else:
            _owner._checkpoint('recovery_before_review')
            published = _recovery_authority._verify_recovery_intent_or_authority(_owner, root, envelope, intent, review)
            physical, next_stage, targets, resume_ref = _recovery_authority._observe_recovery_target_stage(_owner,
                root, envelope, intent, operation_id, published, resume_ref,
            )
        _owner._checkpoint('recovery_inspected')
        if intent is not None and physical != 'committed_noop':
            _owner._verify_observations(root, envelope, intent,
                                 published=physical == 'published_pending_cleanup')
        _owner._require(_owner.journal.read_operation(root, operation_id=operation_id) == envelope
                 and _owner.validate_local(root, envelope) == intent
                 and _owner._read(root, _owner.records.CATALOG_PATH, optional=True) == catalog
                 and legacy_recovery_routes(root) == routes,
                 'same operation/intent/catalog throughout inspection', operation_id, _owner.codec.ReasonCode.INPUT_STALE)
        return {'status': 'inspected', 'operation_id': operation_id,
            'state': None if intent is None else intent['phase'],
            'physical_state': physical, 'next_stage': next_stage, 'target_states': targets,
            'scope_ids': envelope['frozen']['scope_ids'], 'frozen_digest': envelope['frozen_digest'],
            'legacy_routes': routes, 'formal_adoption': False, 'diagnostics': [],
            'resume_ref': resume_ref,
            'eligibility': 'facts only; execute rechecks original admission and leases', **_owner.FLAGS}
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        _owner._fail('complete unchanged recovery evidence', type(error).__name__, resume=_owner._paths(operation_id)[0])
    finally:
        _owner._BOUNDARY.reset(boundary_token)


def recover(_owner, root, *, operation_id):
    """Advance only observed missing steps through the sole commit executor."""
    _owner.journal._operation_key(operation_id)
    try:
        for _ in range(4):
            facts = _owner.inspect_recovery(root, operation_id=operation_id)
            if facts['physical_state'] == 'resolved_by_compensation':
                return facts
            if facts['legacy_routes']:
                _owner._fail('resolve original legacy apply before B recovery', facts['legacy_routes'],
                      _owner.codec.ReasonCode.PENDING, resume=facts['legacy_routes'][0]['resume_ref'])
            if facts['physical_state'] == 'committed_noop':
                return _owner.execute(root, operation_id=operation_id, stage='publish')
            stage = facts['next_stage']
            _owner._require(stage in ('apply', 'verify', 'publish'), 'original reserved operation before recovery',
                     stage, _owner.codec.ReasonCode.UNPUBLISHED)
            result = _owner.execute(root, operation_id=operation_id, stage=stage)
            if result['published']:
                return result
            _owner._checkpoint('recovery_between_steps')
        _owner._fail('bounded legal recovery stages', 'state did not converge', resume=_owner._paths(operation_id)[0])
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        _owner._fail('complete safe recovery; original evidence retained', type(error).__name__, resume=_owner._paths(operation_id)[0])
