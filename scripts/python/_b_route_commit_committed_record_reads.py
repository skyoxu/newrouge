"""Commit committed record reads."""

from __future__ import annotations

from pathlib import Path


def read_committed(_owner, root, *, scope_ids, operation_id, _held_scopes):
    """Protected formal consumption; local proof logs are not clone prerequisites.

    Coordination may initialize ordinary local lock metadata. Formal files are
    never written, repaired or classified from optional trace existence.
    """
    root = Path(root).absolute()
    effective_op = operation_id if operation_id is not None else _owner._READ_OPERATION_ID.get()
    pre_sync_bytes = _owner._READ_PRESYNC_BYTES.get() if effective_op is not None else None
    try:
        before = _owner._read(root, _owner.records.CATALOG_PATH)
        initial = _owner.records.published_bundle(root, catalog_raw=before, scope_ids=scope_ids,
                                           task_join=_owner._task_join(root), _protection=True,
                                           extra_candidates=pre_sync_bytes)
        protection_scopes = initial.pop('_protection_scope_ids')
        if _held_scopes is not None:
            remaining_scopes = sorted(set(protection_scopes) - set(_held_scopes))
            guard = _owner.business_guard(root, remaining_scopes, review_only=True) if remaining_scopes else _owner.nullcontext()
        elif effective_op is not None:
            guard = _owner.business_guard(root, protection_scopes, review_only=True)
        else:
            guard = _owner.business_guard(root, protection_scopes)
        with guard:
            if effective_op is not None:
                from _b_route_operation_scope import STORE as _OP_STORE, _hash as _op_hash
                inv_by_id = {row['operation_id']: row for row in _owner.journal.operation_inventory(root)}
                if effective_op in inv_by_id:
                    _owner._require(
                        _owner.validate_local(root, inv_by_id[effective_op]) is None,
                        'uncommitted operation before durable commit.json',
                        effective_op,
                        _owner.codec.ReasonCode.PENDING,
                    )
                requested_set = set(protection_scopes)
                for row in _owner.journal.active_operation_inventory(root):
                    other_id = row['operation_id']
                    if other_id == effective_op:
                        continue
                    other_scopes = set(row['frozen']['scope_ids'])
                    if other_scopes & requested_set:
                        resume = _OP_STORE + '/operations/' + _op_hash(other_id) + '/operation.json'
                        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
                            _owner.codec.ReasonCode.PENDING, _owner.codec.Stage.BUNDLE, other_id,
                            'nonoverlapping operation', sorted(other_scopes), resume,
                        ))
            _owner._require(_owner._read(root, _owner.records.CATALOG_PATH) == before, 'same catalog under protection', _owner.records.CATALOG_PATH,
                     _owner.codec.ReasonCode.INPUT_STALE)
            import _b_route_adoption as adoption
            tasks = adoption.Snapshot(root)
            joined = adoption._task_context(tasks)
            result = _owner.records.published_bundle(root, catalog_raw=before, scope_ids=scope_ids,
                                              task_join=joined, _protection=True,
                                              extra_candidates=pre_sync_bytes)
            _owner._require(result.pop('_protection_scope_ids') == protection_scopes,
                     'same validated selected business resources under protection', _owner.records.CATALOG_PATH,
                     _owner.codec.ReasonCode.INPUT_STALE)
            _owner._checkpoint('reader_before_catalog_close')
            tasks.verify()
            _owner._require(_owner._read(root, _owner.records.CATALOG_PATH) == before, 'same catalog before and after relevant read',
                     _owner.records.CATALOG_PATH, _owner.codec.ReasonCode.INPUT_STALE)
            return {'status': 'committed', 'formal_adoption': True, **result, **_owner.FLAGS}
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        _owner._fail('complete readable committed chain', type(error).__name__, _owner.codec.ReasonCode.UNPUBLISHED)


def _resolved_result(_owner, operation_id, successor):
    return {'operation_id': operation_id, 'state': 'resolved_by', 'resolved_by': successor,
        'status': 'resolved', 'published': False, 'noop': True, 'formal_adoption': False,
        'resume_ref': _owner._paths(successor)[0], 'diagnostics': [], **_owner.FLAGS}
