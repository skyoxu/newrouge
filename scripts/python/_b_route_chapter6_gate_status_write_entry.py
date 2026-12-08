"""Chapter6 gate status write entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _assemble_status_update_under_lease(_owner, root_path, tid, master_rel, to_status, sync_views, selected_views) -> dict[str, Any]:
    master_path = _owner.inventory.safe_input(root_path, master_rel, allow_logs=False)
    master_doc = _owner.codec.strict_json_loads(master_path.read_bytes())
    tasks_list = ((master_doc.get("master") or {}).get("tasks")) if type(master_doc) is dict else None
    if type(tasks_list) is not list:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=str(tid),
            expected="master.tasks list in tasks.json",
            actual=type(tasks_list).__name__,
            resume_ref=master_rel,
        )
    target_row = next((row for row in tasks_list if type(row) is dict and row.get("id") == tid), None)
    if target_row is None:
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_ENTITY,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=str(tid),
            expected=f"master task id {tid} in {master_rel}",
            actual="not found",
            resume_ref=master_rel,
        )

    before_proj = _owner.protection.task_definition_projection(target_row)
    from_status = target_row.get("status")
    updated_master = _owner.deepcopy(master_doc)
    updated_row = next(row for row in updated_master["master"]["tasks"] if row.get("id") == tid)
    updated_row["status"] = to_status
    after_proj = _owner.protection.task_definition_projection(updated_row)
    if _owner.codec.canonical_digest(before_proj) != _owner.codec.canonical_digest(after_proj):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=str(tid),
            expected="invariant task_definition_projection across status write",
            actual="definition projection changed",
            resume_ref=master_rel,
        )

    view_updates = _prepare_status_view_updates(_owner, root_path, tid, to_status, selected_views, sync_views)

    return {
        "master_path": master_path,
        "updated_master": updated_master,
        "view_updates": view_updates,
        "from_status": from_status,
        "to_status": to_status,
        "definition_digest": _owner.codec.canonical_digest(after_proj),
    }


def _prepare_status_view_updates(_owner, root_path, tid, to_status, selected_views, sync_views):
    view_updates: list[tuple[Path, Any]] = []
    if sync_views:
        for view_name in selected_views:
            vrel = _owner.task_resolver.TRIPLET[view_name]
            vpath = _owner.inventory.safe_input(root_path, vrel, allow_logs=False)
            if not vpath.is_file():
                continue
            vdoc = _owner.codec.strict_json_loads(vpath.read_bytes())
            if type(vdoc) is not list:
                continue
            v_updated = _owner.deepcopy(vdoc)
            changed_v = False
            for vrow in v_updated:
                if type(vrow) is dict and vrow.get("taskmaster_id") == tid:
                    vb = _owner.protection.task_definition_projection(vrow)
                    vrow["status"] = to_status
                    va = _owner.protection.task_definition_projection(vrow)
                    if _owner.codec.canonical_digest(vb) != _owner.codec.canonical_digest(va):
                        _owner._fail(
                            _owner.codec.ReasonCode.CONFLICT,
                            stage=_owner.codec.Stage.CONTENT,
                            entity_id=str(tid),
                            expected="invariant view task_definition_projection",
                            actual="view definition projection changed",
                            resume_ref=vrel,
                        )
                    changed_v = True
            if changed_v:
                view_updates.append((vpath, v_updated))
    return view_updates


def _write_status_with_scoped_leases(_owner, root_path, tid, scopes, _prepare_status_update):
    env_path = _owner.os.environ.get(_owner.ENV_LEASE_PATH)
    env_secret = _owner.os.environ.get(_owner.ENV_LEASE_SECRET)
    if env_path is not None or env_secret is not None:
        receipt = _owner._verify_inherited_lease_receipt(
            root_path,
            tid,
            str(env_path or ""),
            str(env_secret or ""),
        )
        held_scopes = set(receipt["scope_ids"])
        unheld_scopes = tuple(s for s in scopes if s not in held_scopes)
        if not unheld_scopes:
            prepared = _prepare_status_update()
            _owner._atomic_write_json(prepared["master_path"], prepared["updated_master"])
            for vpath, vdoc in prepared["view_updates"]:
                _owner._atomic_write_json(vpath, vdoc)
        else:
            with _owner.op_scope.scope_guard(root_path, unheld_scopes, prepare_under_lease=_prepare_status_update) as prepared:
                _owner._atomic_write_json(prepared["master_path"], prepared["updated_master"])
                for vpath, vdoc in prepared["view_updates"]:
                    _owner._atomic_write_json(vpath, vdoc)
    else:
        with _owner.op_scope.scope_guard(root_path, scopes, prepare_under_lease=_prepare_status_update) as prepared:
            _owner._atomic_write_json(prepared["master_path"], prepared["updated_master"])
            for vpath, vdoc in prepared["view_updates"]:
                _owner._atomic_write_json(vpath, vdoc)
    return prepared


def write_taskmaster_status_guarded(
    _owner, root: Path | str, task_id: Any, to_status: str, *, sync_views: bool,
    target_views: tuple[str, ...] | list[str],
) -> dict[str, Any]:
    """Update Task status under a short scope_guard, keeping tasks.json sole authority and projection invariant."""
    root_path, tid, selected_views, scopes = _owner.validate_taskmaster_status_write_guard(
        root,
        task_id,
        to_status,
        sync_views=sync_views,
        target_views=target_views,
    )
    master_rel = _owner.task_resolver.TRIPLET["master"]

    def _prepare_status_update() -> dict[str, Any]:
        return _assemble_status_update_under_lease(_owner, root_path, tid, master_rel, to_status, sync_views, selected_views)
    prepared = _write_status_with_scoped_leases(_owner, root_path, tid, scopes, _prepare_status_update)

    return {
        "ok": True,
        "task_id": tid,
        "authority_path": master_rel,
        "from_status": prepared["from_status"],
        "to_status": prepared["to_status"],
        "sync_views": bool(sync_views),
        "target_views": list(selected_views),
        "definition_projection_preserved": True,
        "task_definition_digest": prepared["definition_digest"],
        **_owner.INVARIANT_FLAGS,
    }
