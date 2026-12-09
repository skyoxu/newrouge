"""Verify master and view projections before a guarded status-only write."""

from __future__ import annotations


def _prepare_master(m, root_path, tid, to_status, modules):
    _gate, codec, inventory, _op_scope, protection, task_resolver = modules
    master_rel = task_resolver.TRIPLET['master']
    master_path = inventory.safe_input(root_path, master_rel, allow_logs=False)
    inventory.no_reparse(master_path)
    master_doc = codec.strict_json_loads(master_path.read_bytes())
    tasks_list = ((master_doc.get('master') or {}).get('tasks')) if type(master_doc) is dict else None
    if type(tasks_list) is not list:
        raise codec.CodecError(
            codec.Diagnostic(
                codec.ReasonCode.INVALID_TYPE,
                codec.Stage.CONTENT,
                str(tid),
                'master.tasks list in tasks.json',
                type(tasks_list).__name__,
                master_rel,
            )
        )
    target_row = next((row for row in tasks_list if type(row) is dict and row.get('id') == tid), None)
    if target_row is None:
        raise codec.CodecError(
            codec.Diagnostic(
                codec.ReasonCode.UNKNOWN_ENTITY,
                codec.Stage.CONTENT,
                str(tid),
                f'master task id {tid} in {master_rel}',
                'not found',
                master_rel,
            )
        )
    before_proj = protection.task_definition_projection(target_row)
    updated_master = m.deepcopy(master_doc)
    updated_row = next(row for row in updated_master['master']['tasks'] if row.get('id') == tid)
    updated_row['status'] = to_status
    after_proj = protection.task_definition_projection(updated_row)
    if codec.canonical_digest(before_proj) != codec.canonical_digest(after_proj):
        raise codec.CodecError(
            codec.Diagnostic(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                str(tid),
                'invariant task_definition_projection across status write',
                'definition projection changed',
                master_rel,
            )
        )
    return master_path, updated_master


def _prepare_views(m, root_path, tid, selected_views, to_status, modules):
    _gate, codec, inventory, _op_scope, protection, task_resolver = modules
    view_updates = []
    for view_name in selected_views:
        vrel = task_resolver.TRIPLET[view_name]
        vpath = inventory.safe_input(root_path, vrel, allow_logs=False)
        if not vpath.is_file():
            continue
        inventory.no_reparse(vpath)
        vdoc = codec.strict_json_loads(vpath.read_bytes())
        if type(vdoc) is not list:
            raise codec.CodecError(
                codec.Diagnostic(
                    codec.ReasonCode.INVALID_TYPE,
                    codec.Stage.CONTENT,
                    str(tid),
                    f'list in {vrel}',
                    type(vdoc).__name__,
                    vrel,
                )
            )
        v_updated = m.deepcopy(vdoc)
        changed_v = False
        for vrow in v_updated:
            if type(vrow) is dict and vrow.get('taskmaster_id') == tid:
                vb = protection.task_definition_projection(vrow)
                vrow['status'] = to_status
                va = protection.task_definition_projection(vrow)
                if codec.canonical_digest(vb) != codec.canonical_digest(va):
                    raise codec.CodecError(
                        codec.Diagnostic(
                            codec.ReasonCode.CONFLICT,
                            codec.Stage.CONTENT,
                            str(tid),
                            'invariant view task_definition_projection',
                            'view definition projection changed',
                            vrel,
                        )
                    )
                changed_v = True
        if changed_v:
            view_updates.append((vpath, v_updated))
    return view_updates
