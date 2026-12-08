"""Resolve source references, profiles and stored Chapter 7 task views."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _resolve_path(m, value: str | Path) -> Path:
    return value if isinstance(value, Path) else Path(value)


def _normalize_rel_path(m, path: Path) -> str:
    return path.as_posix().lstrip('./')


def _resolve_repo_path(m, repo_root: Path, value: Path) -> Path:
    return value if value.is_absolute() else (repo_root / value)


def _repo_relative_path(m, repo_root: Path, path: Path) -> str:
    try:
        return m._normalize_rel_path(path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return m._normalize_rel_path(path)


def _resolve_overlay_dir(m, repo_root: Path, overlay_root: Path) -> Path:
    resolved = m._resolve_repo_path(repo_root, overlay_root)
    if resolved.name == "08" and (resolved / "overlay-manifest.json").exists():
        return resolved
    manifests = sorted(resolved.glob("*/08/overlay-manifest.json"))
    if manifests:
        return manifests[0].parent
    return resolved


def _overlay_refs_from_root(m, repo_root: Path, overlay_root: Path) -> list[str]:
    manifest = overlay_root / "overlay-manifest.json"
    if manifest.exists():
        payload = m._read_json(manifest)
        files = payload.get("files", {}) if isinstance(payload, dict) else {}
        refs = [
            overlay_root / value
            for value in files.values()
            if isinstance(value, str) and value.strip()
        ]
        return [m._repo_relative_path(repo_root, item) for item in refs]
    refs = [overlay_root / "_index.md", overlay_root / "ACCEPTANCE_CHECKLIST.md"]
    return [m._repo_relative_path(repo_root, item) for item in refs]


def _overlay_index_from_root(m, repo_root: Path, overlay_root: Path) -> str:
    return m._repo_relative_path(repo_root, overlay_root / '_index.md')


def _repo_label_from_tasks_json(m, tasks_json_path: Path) -> str:
    stem = tasks_json_path.stem.lower()
    if stem == 'tasks':
        return 'taskmaster'
    return stem.replace('_', '-').replace('.', '-') or m.DEFAULT_REPO_LABEL


def _today(m) -> str:
    return m.dt.date.today().strftime("%Y-%m-%d")


def _read_json(m, path: Path) -> Any:
    return m.codec.strict_json_loads(path.read_text(encoding="utf-8"))


def _write_json(m, path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _load_master_tasks(m, repo_root: Path, tasks_json_path: Path) -> list[dict[str, Any]]:
    payload = m._read_json(m._resolve_repo_path(repo_root, tasks_json_path))
    tasks = payload.get("master", {}).get("tasks", []) if isinstance(payload, dict) else []
    if not isinstance(tasks, list):
        raise ValueError("tasks.json master.tasks must be a list")
    return tasks


def _load_view_tasks(m, repo_root: Path, rel: Path) -> list[dict[str, Any]]:
    payload = m._read_json(m._resolve_repo_path(repo_root, rel))
    if not isinstance(payload, list):
        raise ValueError(f"{rel} must be a list")
    return payload


def _max_master_id(m, master_tasks: list[dict[str, Any]]) -> int:
    values = [int(item.get("id", 0)) for item in master_tasks if isinstance(item.get("id"), int)]
    return max(values or [0])


def _existing_chapter7_task_ids(m, master_tasks: list[dict[str, Any]]) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in master_tasks:
        if not isinstance(item, dict):
            continue
        details = str(item.get("details") or "")
        title = str(item.get("title") or "")
        marker = "Chapter7 Candidate:"
        if marker in details:
            candidate = details.split(marker, 1)[1].splitlines()[0].strip()
            if candidate and isinstance(item.get("id"), int):
                result[candidate] = int(item["id"])
        elif title.startswith("Wire UI: ") and isinstance(item.get("id"), int):
            result[title.removeprefix("Wire UI: ").strip()] = int(item["id"])
    return result


def _priority_for_bucket(m, bucket: str) -> str:
    raise RuntimeError("use priority_for_bucket(profile, bucket)")


def _view_priority(m, master_priority: str) -> str:
    raise RuntimeError("use view_priority_for_bucket(profile, bucket)")


def _layer_for_bucket(m, bucket: str) -> str:
    raise RuntimeError("use layer_for_bucket(profile, bucket)")


def _merge_refs(m, values: list[Any]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in values:
        value = str(item).strip()
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    return out
