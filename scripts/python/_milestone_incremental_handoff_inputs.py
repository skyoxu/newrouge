"""Load task and requirement identities and baseline regression evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _task_index(m, root: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    master_path = root / ".taskmaster/tasks/tasks.json"
    master = None
    if master_path.is_file():
        master = {str(row["id"]): row for row in m._load(master_path)["master"]["tasks"]}
        result.update({key: dict(row) for key, row in master.items()})
    for rel in (".taskmaster/tasks/tasks_back.json", ".taskmaster/tasks/tasks_gameplay.json"):
        path = root / rel
        if not path.is_file():
            continue
        rows = m._load(path)
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            numeric = str(row.get("taskmaster_id") or "")
            if master is not None and numeric not in master:
                continue
            effective = dict(row)
            if master is not None:
                effective["status"] = master[numeric].get("status")
            for key in ("id", "taskmaster_id"):
                if row.get(key) is not None and str(row[key]).strip():
                    result[str(row[key]).strip()] = effective
    return result


def _task_ids(m, root: Path) -> set[str]:
    return set(m._task_index(root))


def _task_rows(m, root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rel in (".taskmaster/tasks/tasks_back.json", ".taskmaster/tasks/tasks_gameplay.json"):
        path = root / rel
        if path.is_file():
            payload = m._load(path)
            if isinstance(payload, list):
                rows.extend(row for row in payload if isinstance(row, dict))
    return rows


def _canonical_task_id(m, index: dict[str, dict[str, Any]], value: Any) -> str:
    row = index.get(str(value))
    return str(row.get("taskmaster_id") or row.get("id")) if row else str(value)


def _required_old_regressions(m, manifest_path: Path | None, impacted_tasks: set[str], index: dict[str, dict[str, Any]]) -> set[str]:
    required: set[str] = set()
    if manifest_path is None:
        return required
    manifest = m._load(manifest_path)
    if not isinstance(manifest, dict):
        return required
    for flow in manifest.get("flows", []):
        if not isinstance(flow, dict):
            continue
        flow_tasks = {m._canonical_task_id(index, value) for value in (flow.get("task_ids") or [])}
        if flow_tasks & impacted_tasks:
            required.update(str(value) for value in (flow.get("test_ids") or []) if str(value).strip())
        for handoff in flow.get("handoffs") or []:
            if not isinstance(handoff, dict):
                continue
            participants = {
                m._canonical_task_id(index, handoff[key])
                for key in ("producer_task", "consumer_task") if handoff.get(key) is not None
            }
            if participants & impacted_tasks:
                required.update(str(value) for value in (handoff.get("test_ids") or []) if str(value).strip())
    return required


def _active_requirements(m, root: Path) -> set[str]:
    path = root / "logs/ci/task-generation/semantic-requirements.v1.json"
    if not path.is_file():
        return set()
    payload = m._load(path)
    return {
        str(row.get("requirement_id"))
        for row in payload.get("requirements", [])
        if isinstance(row, dict)
        and row.get("requirement_id")
        and str(row.get("status", "active")).lower() == "active"
    }


def _requirements_by_block(m, root: Path) -> dict[str, set[str]]:
    path = root / "logs/ci/task-generation/semantic-requirements.v1.json"
    if not path.is_file():
        return {}
    mapping: dict[str, set[str]] = {}
    for row in m._load(path).get("requirements", []):
        if not isinstance(row, dict) or str(row.get("status", "active")).lower() != "active":
            continue
        for block_id in row.get("source_block_ids", []):
            mapping.setdefault(str(block_id), set()).add(str(row.get("requirement_id")))
    return mapping
