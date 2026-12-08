"""Apply the existing status-specific gates, lease and replay rules."""

from __future__ import annotations

from typing import Any


def apply(m, op, path, view, task_id, to_status, dry_run, inferred_root, modules):
    ch6_gate, codec, inventory, op_scope, protection, task_resolver = modules
    if view == 'tasks_json':
        sync_views = False
        target_views: tuple[str, ...] = ('back', 'gameplay')
    elif view == 'tasks_back':
        sync_views = True
        target_views = ('back',)
    elif view == 'tasks_gameplay':
        sync_views = True
        target_views = ('gameplay',)
    else:
        sync_views = True
        target_views = ('back', 'gameplay')
    try:
        # Validate status/view/B-route guards and compute scopes covering all 3 triplet views.
        root_path, tid, selected_views, base_scopes = ch6_gate.validate_taskmaster_status_write_guard(
            inferred_root,
            task_id,
            to_status,
            sync_views=sync_views,
            target_views=target_views,
        )
        all_triplet_paths = [
            task_resolver.TRIPLET['master'],
            task_resolver.TRIPLET['back'],
            task_resolver.TRIPLET['gameplay'],
        ]
        scopes = op_scope.resource_scopes(target_paths=all_triplet_paths, task_ids=[tid])
        env_path = m.os.environ.get(ch6_gate.ENV_LEASE_PATH)
        env_secret = m.os.environ.get(ch6_gate.ENV_LEASE_SECRET)
        has_lease_env = env_path is not None or env_secret is not None

        def _prepare_checked_update():
            request = (op, path, view, task_id, to_status, dry_run)
            return _prepare_update(m, root_path, tid, selected_views, sync_views, request, modules)

        def _commit_if_live(prepared: dict[str, Any]) -> None:
            if dry_run or prepared.get('blocked') is not None:
                return
            ch6_gate._atomic_write_json(prepared['master_path'], prepared['updated_master'])
            for vpath, vdoc in prepared['view_updates']:
                ch6_gate._atomic_write_json(vpath, vdoc)

        if has_lease_env:
            receipt = ch6_gate._verify_inherited_lease_receipt(
                root_path,
                tid,
                str(env_path or ''),
                str(env_secret or ''),
            )
            held_scopes = set(receipt['scope_ids'])
            unheld_scopes = tuple(s for s in scopes if s not in held_scopes)
            if not unheld_scopes:
                prepared = _prepare_checked_update()
                _commit_if_live(prepared)
            else:
                with op_scope.scope_guard(
                    root_path, unheld_scopes, prepare_under_lease=_prepare_checked_update
                ) as prepared:
                    _commit_if_live(prepared)
        else:
            with op_scope.scope_guard(
                root_path, scopes, prepare_under_lease=_prepare_checked_update
            ) as prepared:
                _commit_if_live(prepared)
        if prepared.get('blocked') is not None:
            return prepared['blocked']
        return _result(op, path, view, task_id, to_status, dry_run, prepared)
    except (ch6_gate.Chapter6GateBlockedError, codec.CodecError, ValueError, OSError, m.json.JSONDecodeError) as exc:
        return _failure(m, op, path, view, task_id, to_status, dry_run, exc, modules)


def _result(op, path, view, task_id, to_status, dry_run, prepared):
    return {
        'path': str(path.resolve()).replace('\\', '/'),
        'view': view,
        'task_id': task_id,
        'task_ref': op.get('task_ref', ''),
        'from_status': op.get('from_status', ''),
        'to_status': to_status,
        'applied': bool(prepared.get('updated')),
        'dry_run': dry_run,
        'guarded_write': True,
        'definition_projection_preserved': True,
        'runtime_verified': False,
        'default_b_enabled': False,
    }



def _failure(m, op, path, view, task_id, to_status, dry_run, exc, modules):
    ch6_gate, codec, _inventory, _op_scope, _protection, _task_resolver = modules
    if isinstance(exc, ch6_gate.Chapter6GateBlockedError):
        reason_code = str(exc.gate_result.get('reason_code') or 'conflict')
        diagnostics = list(exc.gate_result.get('diagnostics') or [])
    elif isinstance(exc, codec.CodecError):
        diag = exc.diagnostic.to_dict()
        reason_code = str(diag.get('reason_code') or 'conflict')
        diagnostics = [diag]
    elif isinstance(exc, m.json.JSONDecodeError):
        reason_code = codec.ReasonCode.INVALID_JSON.value
        diagnostics = [{'reason_code': reason_code, 'actual': str(exc)}]
    elif isinstance(exc, OSError):
        reason_code = codec.ReasonCode.READ_ERROR.value
        diagnostics = [{'reason_code': reason_code, 'actual': str(exc)}]
    else:
        reason_code = codec.ReasonCode.INVALID_ARGUMENT.value
        diagnostics = [{'reason_code': reason_code, 'actual': str(exc)}]
    return {
        'path': str(path.resolve()).replace('\\', '/'),
        'view': view,
        'task_id': task_id,
        'task_ref': op.get('task_ref', ''),
        'from_status': op.get('from_status', ''),
        'to_status': to_status,
        'applied': False,
        'dry_run': dry_run,
        'guarded_write': True,
        'reason_code': reason_code,
        'diagnostics': diagnostics,
        'runtime_verified': False,
        'default_b_enabled': False,
    }


def _mature_done_blocked(codec, op, path, view, task_id, to_status, dry_run, found_status, found_view):
    diag = codec.Diagnostic(
        codec.ReasonCode.CONFLICT,
        codec.Stage.CONTENT,
        str(task_id),
        {'mature_done_status_preserved': True, 'return_stage': '3C'},
        {
            'current_status': found_status,
            'attempted_to_status': to_status,
            'view': found_view,
            'return_stage': '3C',
        },
        '.taskmaster/tasks/tasks.json',
    ).to_dict()
    return {
        'path': str(path.resolve()).replace('\\', '/'),
        'view': view,
        'task_id': task_id,
        'task_ref': op.get('task_ref', ''),
        'from_status': op.get('from_status', found_status),
        'to_status': to_status,
        'applied': False,
        'dry_run': dry_run,
        'guarded_write': True,
        'done_status_preserved': True,
        'error': 'cannot_clear_mature_done_status',
        'reason_code': codec.ReasonCode.CONFLICT.value,
        'diagnostics': [diag],
        'runtime_verified': False,
        'default_b_enabled': False,
    }



def _prepare_update(m, root_path, tid, selected_views, sync_views, request, modules):
    op, path, view, task_id, to_status, dry_run = request
    is_mature, found_status, found_view = m._check_all_triplet_mature_done(
        root_path,
        task_id=tid,
        target_path=path,
        view=view,
        to_status=to_status,
    )
    if is_mature and found_status is not None and found_view is not None:
        return {'blocked': _mature_done_blocked(modules[1], op, path, view, task_id, to_status, dry_run, found_status, found_view)}

    master_path, updated_master = m._mutate._prepare_master(m, root_path, tid, to_status, modules)
    view_updates = m._mutate._prepare_views(m, root_path, tid, selected_views, to_status, modules) if sync_views else []
    return {
        'blocked': None,
        'master_path': master_path,
        'updated_master': updated_master,
        'view_updates': view_updates,
        'updated': True,
    }
