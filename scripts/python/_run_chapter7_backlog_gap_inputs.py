"""Read existing Chapter 7 evidence and tokenize task coverage."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _today(m) -> str:
    return m.dt.date.today().strftime("%Y-%m-%d")


def _read_json(m, path: Path) -> Any:
    return m.codec.strict_json_loads(path.read_text(encoding="utf-8"))


def _read_text(m, path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _resolve_path(m, repo_root: Path, value: str | Path) -> Path:
    path = value if isinstance(value, Path) else Path(value)
    return path if path.is_absolute() else (repo_root / path)


def _contract_path(m, repo_root: Path, value: Path) -> str:
    resolved = m._resolve_path(repo_root, value)
    return str(resolved.resolve()).replace("\\", "/")


def _normalize_rel(m, path: Path) -> str:
    s = path.as_posix()
    while s.startswith("./"):
        s = s.removeprefix("./")
    return s


def _tokenize(m, text: str) -> set[str]:
    stop = {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "into",
        "from",
        "can",
        "are",
        "but",
        "all",
        "not",
        "you",
        "your",
        "their",
        "then",
        "than",
        "only",
        "through",
        "have",
        "has",
        "had",
        "will",
        "would",
        "should",
        "could",
        "must",
        "being",
        "player",
        "game",
        "system",
        "task",
        "implement",
        "create",
        "develop",
        "design",
        "build",
        "wire",
        "surfaces",
        "surface",
    }
    words = m.re.findall(r"[A-Za-z0-9][A-Za-z0-9\\-]+", text.lower())
    return {word for word in words if len(word) > 2 and word not in stop}


def _load_tasks(m, repo_root: Path, tasks_json_path: Path) -> list[dict[str, Any]]:
    payload = m._read_json(m._resolve_path(repo_root, tasks_json_path))
    tasks = payload.get("master", {}).get("tasks", []) if isinstance(payload, dict) else []
    if not isinstance(tasks, list):
        raise ValueError("tasks.json master.tasks must be a list")
    return [item for item in tasks if isinstance(item, dict)]


def _task_text(m, task: dict[str, Any]) -> str:
    parts = [
        str(task.get("title") or ""),
        str(task.get("description") or ""),
        str(task.get("details") or ""),
    ]
    for subtask in task.get("subtasks") or []:
        if isinstance(subtask, dict):
            parts.extend(
                [
                    str(subtask.get("title") or ""),
                    str(subtask.get("description") or ""),
                    str(subtask.get("details") or ""),
                ]
            )
    return "\n".join(parts)


def _score(m, query_tokens: set[str], task_tokens: set[str], title_tokens: set[str]) -> float:
    if not query_tokens or not task_tokens:
        return 0.0
    shared = query_tokens & task_tokens
    if not shared:
        return 0.0
    jaccard = len(shared) / max(1, len(query_tokens | task_tokens))
    query_coverage = len(shared) / max(1, len(query_tokens))
    title_bonus = len(query_tokens & title_tokens) * 0.03
    return round((jaccard * 0.45) + (query_coverage * 0.55) + title_bonus, 4)


def _parse_epic_stories(m, epics_text: str) -> list[dict[str, str]]:
    stories: list[dict[str, str]] = []
    current_epic = ""
    for raw in epics_text.splitlines():
        line = raw.strip()
        if line.startswith("## Epic "):
            current_epic = line
            continue
        if line.startswith("- As a "):
            stories.append({"epic": current_epic, "story": line[2:].strip()})
    return stories


def _extract_duplicate_clusters(m, duplicate_audit_text: str) -> list[str]:
    clusters: list[str] = []
    capture = False
    for raw in duplicate_audit_text.splitlines():
        line = raw.strip()
        if line == "## High-overlap clusters":
            capture = True
            continue
        if capture and line.startswith("### "):
            clusters.append(line.removeprefix("### ").strip())
        elif capture and line.startswith("## "):
            break
    return clusters
