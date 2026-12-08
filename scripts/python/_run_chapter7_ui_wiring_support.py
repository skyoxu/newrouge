"""Resolve task paths and read bounded UI evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _today(m) -> str:
    return m.dt.date.today().strftime('%Y-%m-%d')


def _run(m, cmd: list[str], *, cwd: Path) -> tuple[int, str]:
    proc = m.subprocess.run(cmd, cwd=str(cwd), stdout=m.subprocess.PIPE, stderr=m.subprocess.STDOUT, text=True, encoding='utf-8', errors='ignore', check=False)
    return proc.returncode, proc.stdout or ''


def _write(m, path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8', newline='\n')


def _script_path(m, name: str) -> str:
    return str((m.Path(m.__file__).resolve().parent / name))


def _sha256_file(m, path: Path) -> str:
    return m.hashlib.sha256(path.read_bytes()).hexdigest()


def _optional_resolved_path(m, repo_root: Path, value: Path | None) -> Path | None:
    if value is None:
        return None
    return value if value.is_absolute() else (repo_root / value)


def _contract_path(m, repo_root: Path, value: Path | None) -> str:
    if value is None:
        return ''
    resolved = m._optional_resolved_path(repo_root, value)
    if resolved is None:
        return ''
    return str(resolved.resolve()).replace('\\', '/')


def _canonical_input_snapshot(m, source_payload: dict[str, Any]) -> dict[str, Any]:
    if not source_payload:
        return {}
    return {
        'action': source_payload.get('action'),
        'repo_root': source_payload.get('repo_root'),
        'source_files': source_payload.get('source_files', []),
        'task_scope': source_payload.get('task_scope', {}),
        'completed_master_tasks_count': source_payload.get('completed_master_tasks_count'),
        'needed_wiring_features_count': source_payload.get('needed_wiring_features_count'),
        'feature_family_counts': source_payload.get('feature_family_counts', {}),
        'needed_wiring_features': source_payload.get('needed_wiring_features', []),
    }


def _read_text_if_exists(m, path: Path) -> str:
    try:
        return path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return ''


def _scene_has_surface_nodes(
    m,
    repo_root: Path,
    scene_rel_path: str,
    surfaces: list[str],
    *,
    profile: dict[str, Any],
) -> list[str]:
    scene_path = (repo_root / scene_rel_path).resolve()
    scene_text = m._read_text_if_exists(scene_path)
    if not scene_text:
        return []

    present: list[str] = []
    for surface in surfaces:
        aliases = m.surface_aliases(profile, surface)
        if any(f'[node name="{alias}"' in scene_text for alias in aliases):
            present.append(surface)
    return present


def _extract_section(m, text: str, heading: str | list[str]) -> str:
    headings = {heading} if isinstance(heading, str) else set(heading)
    lines = text.splitlines()
    capture = False
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped in headings:
            capture = True
            continue
        if capture and (stripped.startswith('## ') or stripped.startswith('### ')):
            break
        if capture:
            out.append(line)
    return '\n'.join(out)


def _normalize_table_cell(m, value: str) -> str:
    normalized = value.strip()
    if normalized.startswith('`') and normalized.endswith('`') and len(normalized) >= 2:
        normalized = normalized[1:-1].strip()
    return normalized


def _split_path_list(m, value: str) -> list[str]:
    normalized = m._normalize_table_cell(value).replace('`', '')
    if not normalized:
        return []
    return [item.strip() for item in normalized.split(',') if item.strip()]


def _dedupe_keep_order(m, values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value in seen or not value:
            continue
        seen.add(value)
        result.append(value)
    return result


def _pick_evidence_status(m, evidence_statuses: list[str]) -> str:
    if any(status == 'docs-only' for status in evidence_statuses):
        return 'docs-only'
    if any(status == 'partial' for status in evidence_statuses):
        return 'partial'
    if any(status == 'test-only' for status in evidence_statuses):
        return 'test-only'
    if evidence_statuses and all(status == 'runtime' for status in evidence_statuses):
        return 'runtime'
    return 'unknown'


def _surface_closure_status(m, surface: str, implemented_surfaces: list[str], *, profile: dict[str, Any]) -> str:
    aliases = set(m.surface_aliases(profile, surface))
    return 'implemented' if any(alias in implemented_surfaces for alias in aliases) else 'pending'


def _surface_present_in_paths(m, surface: str, paths: list[str], *, profile: dict[str, Any]) -> bool:
    aliases = set(m.surface_aliases(profile, surface))
    normalized_paths = [path.strip() for path in paths if path.strip()]
    return any(path in aliases or any(alias in path for alias in aliases) for path in normalized_paths)


def _load_task_status_views(
    m,
    *,
    repo_root: Path,
    tasks_json_path: Path,
    tasks_back_path: Path,
    tasks_gameplay_path: Path,
) -> dict[str, dict[int, dict[str, Any]]]:
    tasks_json = m._load_json_if_exists(tasks_json_path if tasks_json_path.is_absolute() else (repo_root / tasks_json_path))
    tasks_back = m._load_json_if_exists(tasks_back_path if tasks_back_path.is_absolute() else (repo_root / tasks_back_path))
    tasks_gameplay = m._load_json_if_exists(tasks_gameplay_path if tasks_gameplay_path.is_absolute() else (repo_root / tasks_gameplay_path))
    master_index: dict[int, dict[str, Any]] = {}
    for item in tasks_json.get('master', {}).get('tasks', []):
        if isinstance(item, dict) and isinstance(item.get('id'), int):
            master_index[item['id']] = item
    back_index: dict[int, dict[str, Any]] = {}
    if isinstance(tasks_back, list):
        for item in tasks_back:
            if isinstance(item, dict) and isinstance(item.get('taskmaster_id'), int):
                back_index[item['taskmaster_id']] = item
    gameplay_index: dict[int, dict[str, Any]] = {}
    if isinstance(tasks_gameplay, list):
        for item in tasks_gameplay:
            if isinstance(item, dict) and isinstance(item.get('taskmaster_id'), int):
                gameplay_index[item['taskmaster_id']] = item
    return {
        'tasks_json': master_index,
        'tasks_back': back_index,
        'tasks_gameplay': gameplay_index,
    }
