"""Validate each gameplay selection against the existing runtime gate."""

from __future__ import annotations

from pathlib import Path


def verify(
    m,
    root: Path,
    godot_bin: str,
    timeout: int,
    task_id: str | None,
    global_timeout: int,
    task_ids: list[str] | None,
    all_gameplay: bool,
    mode: str,
) -> dict:
    lock = m.base_dir(root) / 'runtime/batch.lock'
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError('Another runtime batch is active; inspect batch.lock after an interrupted run')
    try:
        return m._verify(root, godot_bin, timeout, task_id, global_timeout, task_ids, all_gameplay, mode)
    finally:
        lock.rmdir()


def _verify(
    m,
    root: Path,
    godot_bin: str,
    timeout: int,
    task_id: str | None,
    global_timeout: int,
    task_ids: list[str] | None,
    all_gameplay: bool,
    mode: str,
) -> dict:
    if mode not in ('main', 'workspace'):
        raise ValueError('Unknown runtime mode')
    if all_gameplay and (task_id is not None or task_ids is not None):
        raise ValueError("--all-gameplay cannot be combined with task selection")

    pre_gate_ids, gate = _initial_gate(m, root, task_ids, task_id, mode)
    scan_revision, tasks, selected_ids, task_id = _select_gameplay(m, root, task_ids, task_id, all_gameplay, mode)
    gate = _recheck_scope(m, root, tasks, pre_gate_ids, gate, mode)
    return m._execution._verify_under_lease(
        m, root, godot_bin, timeout, task_id, global_timeout, mode, gate, scan_revision, tasks, selected_ids,
    )


def _initial_gate(m, root, task_ids, task_id, mode):
    pre_gate_ids: list[str] | None = None
    if task_ids is not None:
        pre_selected = {m._task_id(value) for value in task_ids}
        if not pre_selected:
            raise ValueError("At least one task id is required")
        pre_gate_ids = sorted(pre_selected, key=int)
    elif task_id is not None:
        pre_gate_ids = [m._task_id(task_id)]
    else:
        pre_gate_ids = m._discover_live_all_gameplay_gate_ids(root)
    if pre_gate_ids is not None:
        pre_gate_res = m._b_route_parity.enforce_runtime_task_gate(
            root,
            pre_gate_ids,
            mode=mode,
            consumer="project_health_runtime",
        )
        if not pre_gate_res.get("ok"):
            raise m.RuntimeGateBlockedError(pre_gate_res)
    else:
        pre_gate_res = None
    return pre_gate_ids, pre_gate_res



def _select_gameplay(m, root, task_ids, task_id, all_gameplay, mode):
    scan_path = m.base_dir(root) / "latest.json"
    has_live_triplet = (
        (root / ".taskmaster/tasks/tasks_gameplay.json").is_file()
        and (root / ".taskmaster/tasks/tasks.json").is_file()
    )
    if scan_path.exists():
        state = m.read_json(scan_path)
        scan_revision = state.get("revision")
    elif mode == "workspace" and has_live_triplet:
        state = {}
        scan_revision = m._main_revision(root) or "workspace"
    else:
        raise ValueError("A successful local source scan is required before runtime verification")

    tasks = m._gameplay_tasks(root, state, include_all=all_gameplay)
    selected_ids = None
    if task_ids is not None:
        selected_ids = {m._task_id(value) for value in task_ids}
        if not selected_ids:
            raise ValueError("At least one task id is required")
        tasks = [task for task in tasks if task.get("taskmaster_id") in selected_ids]
        found_ids = {task.get("taskmaster_id") for task in tasks}
        missing = sorted(selected_ids - found_ids, key=int)
        if missing:
            raise ValueError(f"Runtime-eligible gameplay tasks not found: {','.join(missing)}")
    elif task_id is not None:
        task_id = m._task_id(task_id)
        tasks = [task for task in tasks if task.get("taskmaster_id") == task_id]
        if not tasks:
            raise ValueError("Runtime-eligible gameplay task not found")
    return scan_revision, tasks, selected_ids, task_id



def _recheck_scope(m, root, tasks, pre_gate_ids, pre_gate_res, mode):
    all_gate_ids = sorted(
        {
            *(pre_gate_ids or []),
            *(task.get("taskmaster_id") for task in tasks if task.get("taskmaster_id")),
        },
        key=int,
    )
    if pre_gate_res is None or all_gate_ids != list(pre_gate_ids or []):
        pre_gate_res = m._b_route_parity.enforce_runtime_task_gate(
            root,
            all_gate_ids,
            mode=mode,
            consumer="project_health_runtime",
        )
        if not pre_gate_res.get("ok"):
            raise m.RuntimeGateBlockedError(pre_gate_res)
    return pre_gate_res
