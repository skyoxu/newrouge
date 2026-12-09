"""Resolve repository artifacts and task context."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _repo_rel(m, root: Path, path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


def _resolve_path(m, root: Path, raw: str) -> Path:
    path = m.Path(str(raw or "").strip())
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _today(m) -> str:
    return m.date.today().isoformat()


def _default_output_paths(m, root: Path, task_id: str) -> tuple[Path, Path]:
    slug = f"task-{task_id}" if task_id else "task-unknown"
    base = root / "logs" / "ci" / m._today() / "task-resume"
    return base / f"{slug}-resume-summary.json", base / f"{slug}-resume-summary.md"


def _load_optional_agent_review(m, root: Path, out_dir_rel: str) -> dict[str, Any]:
    if not out_dir_rel:
        return {}
    path = m._resolve_path(root, f"{out_dir_rel}/agent-review.json")
    if not path.exists():
        return {}
    try:
        payload = m._read_json(path)
    except Exception:
        return {}
    payload["_path"] = m._repo_rel(root, path)
    return payload


def _active_task_json_path(m, root: Path, task_id: str) -> Path:
    return root / "logs" / "ci" / "active-tasks" / f"task-{task_id}.active.json"


def _resolve_latest_out_dir(m, root: Path, latest_payload: dict[str, Any]) -> Path | None:
    for key in ("latest_out_dir", "summary_path", "execution_context_path", "repair_guide_json_path", "repair_guide_md_path"):
        raw = str(latest_payload.get(key) or "").strip()
        if not raw:
            continue
        candidate = m._resolve_path(root, raw)
        if key != "latest_out_dir":
            candidate = candidate.parent
        if candidate.exists():
            return candidate
    return None


def _load_active_task(m, root: Path, task_id: str) -> dict[str, Any]:
    if not task_id:
        return {}
    path = m._active_task_json_path(root, task_id)
    if not path.exists():
        return {}
    try:
        payload = m._read_json(path)
    except Exception:
        return {}
    payload["_path"] = m._repo_rel(root, path)
    return payload
