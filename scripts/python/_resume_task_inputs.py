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


def _extract_scalar_tokens(m, value: str) -> list[str]:
    text = str(value or "").strip()
    if not text or text.lower().startswith("n/a"):
        return []
    tokens: list[str] = []
    for chunk in text.split(","):
        item = chunk.strip().strip("`").strip()
        if item:
            tokens.append(item)
    return tokens


def _doc_match_score(m, *, fields: dict[str, str], task_id: str, run_id: str, latest_rel: str) -> int:
    score = 0
    task_tokens = m._extract_scalar_tokens(fields.get("Related task id(s)", ""))
    run_tokens = m._extract_scalar_tokens(fields.get("Related run id", ""))
    latest_tokens = [item.replace("\\", "/").lstrip("./") for item in m.extract_repo_paths(fields.get("Related latest.json", ""))]
    if task_id and task_id in task_tokens:
        score += 100
    if run_id and run_id in run_tokens:
        score += 10
    if latest_rel and latest_rel in latest_tokens:
        score += 1
    return score


def _find_related_docs(m, root: Path, dir_name: str, *, task_id: str, run_id: str, latest_rel: str) -> list[str]:
    doc_dir = root / dir_name
    if not doc_dir.exists():
        return []
    matches: list[tuple[int, float, str]] = []
    for path in doc_dir.glob("*.md"):
        if m.is_readme(path) or m.is_template(path):
            continue
        fields = m.parse_fields(path)
        score = m._doc_match_score(fields=fields, task_id=task_id, run_id=run_id, latest_rel=latest_rel)
        if score <= 0:
            continue
        matches.append((score, path.stat().st_mtime, m._repo_rel(root, path)))
    matches.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [item[2] for item in matches]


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
