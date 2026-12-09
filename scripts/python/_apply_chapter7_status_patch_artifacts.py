"""Read and update task status facts without changing task definitions."""

from __future__ import annotations

from _b_route_codec import strict_json_loads as _strict_json_loads

from pathlib import Path
from typing import Any


def _today(m) -> str:
    return m.dt.date.today().strftime('%Y-%m-%d')


def _load_json(m, path: Path) -> Any:
    return _strict_json_loads(path.read_text(encoding='utf-8'))


def _write_json(m, path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def _apply_master_status(m, data: dict[str, Any], *, task_id: int, to_status: str) -> bool:
    for item in data.get('master', {}).get('tasks', []):
        if isinstance(item, dict) and item.get('id') == task_id:
            item['status'] = to_status
            return True
    return False


def _apply_view_status(m, data: list[dict[str, Any]], *, task_id: int, to_status: str) -> bool:
    for item in data:
        if isinstance(item, dict) and item.get('taskmaster_id') == task_id:
            item['status'] = to_status
            return True
    return False


def _infer_repo_root_for_task_file(m, path: Path, *, explicit_repo_root: Path | None) -> Path | None:
    if explicit_repo_root is not None:
        return explicit_repo_root.resolve()
    resolved = path.resolve()
    parts = [p.lower() for p in resolved.parts]
    for idx in range(len(parts) - 2):
        if parts[idx] == '.taskmaster' and parts[idx + 1] == 'tasks':
            return Path(*resolved.parts[:idx])
    for parent in resolved.parents:
        if (
            (parent / 'docs' / 'planning' / 'b-route').exists()
            or (parent / '.taskmaster' / 'tasks').exists()
            or (parent / '.git').exists()
        ):
            return parent
    return None


def _extract_status_from_doc(m, doc: Any, *, is_master: bool, task_id: int) -> str:
    if is_master:
        if not isinstance(doc, dict):
            raise ValueError('master tasks.json must be a JSON object')
        tasks = doc.get('master', {}).get('tasks', [])
        if not isinstance(tasks, list):
            raise ValueError('master.tasks must be a list')
        for mrow in tasks:
            if isinstance(mrow, dict) and mrow.get('id') == task_id:
                return str(mrow.get('status') or '').strip().lower()
        return ''
    if not isinstance(doc, list):
        raise ValueError('task view JSON must be a list')
    for vrow in doc:
        if isinstance(vrow, dict) and vrow.get('taskmaster_id') == task_id:
            return str(vrow.get('status') or '').strip().lower()
    return ''


def _check_all_triplet_mature_done(m, root_path: Path, *, task_id: int, target_path: Path, view: str, to_status: str) -> tuple[bool, str | None, str | None]:
    """Fail-closed check across all three triplet files plus target_path for mature done status."""
    import _b_route_codec as codec
    import _b_route_inventory as inventory
    import _b_route_task_resolver as task_resolver

    to_norm = to_status.strip().lower()
    candidates: list[tuple[str, Path, bool]] = [
        ('tasks_json', inventory.safe_input(root_path, task_resolver.TRIPLET['master'], allow_logs=False), True),
        ('tasks_back', inventory.safe_input(root_path, task_resolver.TRIPLET['back'], allow_logs=False), False),
        ('tasks_gameplay', inventory.safe_input(root_path, task_resolver.TRIPLET['gameplay'], allow_logs=False), False),
    ]
    seen_resolved = {p.resolve() for _v, p, _m in candidates}
    if target_path.exists() and target_path.resolve() not in seen_resolved:
        candidates.append((view or 'target', target_path.resolve(), view == 'tasks_json'))

    for view_label, fpath, is_master in candidates:
        if not fpath.is_file():
            continue
        inventory.no_reparse(fpath)
        doc = codec.strict_json_loads(fpath.read_bytes())
        live_status = m._extract_status_from_doc(doc, is_master=is_master, task_id=task_id)
        if live_status in m._MATURE_DONE_STATUSES and to_norm not in m._MATURE_DONE_STATUSES:
            return True, live_status, view_label
    return False, None, None
