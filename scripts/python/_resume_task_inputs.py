"""Resolve repository artifacts and task context."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from validate_recovery_docs import extract_repo_paths, is_readme, is_template, parse_fields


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


def _tokens(value: str) -> list[str]:
    text = str(value or '').strip()
    if not text or text.lower().startswith(('n/a', 'none')):
        return []
    return [token.strip().strip('`').strip() for token in text.split(',') if token.strip().strip('`').strip()]


def _normalized_path(value: str) -> str:
    text = str(value or '').strip().replace('\\', '/')
    while text.startswith('./'):
        text = text[2:]
    return text


def _match_score(fields: dict[str, str], *, task_id: str, run_id: str, latest_rel: str) -> int:
    tasks = _tokens(fields.get('Related task id(s)', ''))
    runs = _tokens(fields.get('Related run id', ''))
    task_match = bool(task_id and task_id in tasks)
    run_match = bool(run_id and run_id in runs)
    # A copied run/pointer link cannot override an explicit different task.
    if task_id and tasks and not task_match:
        return 0
    if run_id and runs and not run_match and not task_match:
        return 0
    pointers = [_normalized_path(item) for item in extract_repo_paths(fields.get('Related latest.json', ''))]
    pointer_match = bool(latest_rel and _normalized_path(latest_rel) in pointers)
    return 100 * task_match + 10 * run_match + int(pointer_match)


def find_related_docs(root: Path, dir_name: str, *, task_id: str, run_id: str, latest_rel: str) -> list[str]:
    """Rank exact task/run bindings first; retain task history as related evidence.

    Equal bindings use the versioned filename for reproducible ordering across
    checkouts. Filesystem modification times carry no recovery authority.
    """
    matches: list[tuple[int, str]] = []
    for path in (root / dir_name).glob('*.md'):
        if is_readme(path) or is_template(path):
            continue
        try:
            relative = path.resolve().relative_to(root.resolve()).as_posix()
            fields = parse_fields(path)
        except (OSError, UnicodeError, ValueError):
            continue
        score = _match_score(fields, task_id=task_id, run_id=run_id, latest_rel=latest_rel)
        if score:
            matches.append((score, relative))
    return [relative for _score, relative in sorted(matches, reverse=True)]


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
