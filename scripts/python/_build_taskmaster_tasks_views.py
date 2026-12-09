"""Read and reconcile task view records and dependency identities."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def load_tasks(m, task_file: Path) -> List[Dict]:
    if not task_file.exists():
        return []
    data = m.codec.strict_json_loads(task_file.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "tasks" in data and isinstance(data["tasks"], list):
        return data["tasks"]
    return []


def _merge_view_task(m, existing: Dict[str, Any], incoming: Dict[str, Any], tid: str, *, numeric_group: bool) -> Dict[str, Any]:
    merged = dict(existing)
    for key, value in incoming.items():
        if key == "id":
            continue
        if key in merged and merged[key] != value:
            if numeric_group and key == "taskmaster_exported":
                merged[key] = bool(merged[key]) or bool(value)
                continue
            if numeric_group and key in {"story_id", "description", "owner"}:
                # Distinct source tasks may share a numeric Taskmaster task. Keep
                # each source's identity in the view; do not silently choose one.
                merged[key] = " / ".join(dict.fromkeys([str(merged[key]), str(value)]))
                continue
            if numeric_group and key in {"depends_on", "dependencies"}:
                merged[key] = list(dict.fromkeys([*merged[key], *value]))
                continue
            if numeric_group and key == "status":
                # A shared master task cannot be done while either source view is pending.
                merged[key] = next((state for state in ("blocked", "in-progress", "pending", "deferred", "cancelled") if state in {str(merged[key]), str(value)}), "done")
                continue
            if key in {"taskmaster_id", "status", "depends_on", "dependencies"}:
                raise ValueError(f"conflicting cross-view field for {tid}: {key}")
            if isinstance(merged[key], list) and isinstance(value, list):
                merged[key] = list(dict.fromkeys([*merged[key], *value]))
                continue
            if value in ("", None, [], {}):
                continue
            if merged[key] in ("", None, [], {}):
                merged[key] = value
                continue
            raise ValueError(f"conflicting cross-view field for {tid}: {key}")
        else:
            merged[key] = value
    return merged


def build_all_tasks(m, task_files: List[Path]) -> Dict[str, Dict]:
    """Load tasks from views and merge shared string ids without last-writer-wins."""
    all_tasks: Dict[str, Dict] = {}
    for path in task_files:
        tasks = m.load_tasks(path)
        for t in tasks:
            tid = t.get("id")
            if not tid:
                continue
            key = str(tid)
            if key in all_tasks:
                all_tasks[key] = m._merge_view_task(all_tasks[key], t, key)
            else:
                all_tasks[key] = dict(t)
    return all_tasks


def get_dependencies(m, t: Dict) -> List[str]:
    deps = t.get("depends_on") or t.get("dependencies") or []
    return [d for d in deps if isinstance(d, str) and d]


def compute_closure(m, all_tasks: Dict[str, Dict], root_ids: Set[str]) -> Set[str]:
    """Compute dependency closure starting from root_ids."""
    closure: Set[str] = set()
    stack: List[str] = list(root_ids)
    while stack:
        tid = stack.pop()
        if tid in closure:
            continue
        closure.add(tid)
        t = all_tasks.get(tid)
        if not t:
            continue
        for dep in m.get_dependencies(t):
            if dep not in closure:
                stack.append(dep)
    return closure


def map_status(m, status: str | None) -> str:
    if not status:
        return "pending"
    s = status.strip().lower()
    if s in {"pending", "in-progress", "done", "deferred", "cancelled", "blocked"}:
        return s
    if s in {"in_progress", "inprogress"}:
        return "in-progress"
    if s in {"completed", "complete"}:
        return "done"
    return "pending"


def map_priority(m, priority: str | None) -> str:
    if not priority:
        return "medium"
    p = priority.strip().upper()
    if p in {"HIGH", "MEDIUM", "LOW"}:
        return p.lower()
    if p in {"P0", "P1"}:
        return "high"
    if p == "P2":
        return "medium"
    if p in {"P3", "P4"}:
        return "low"
    return "medium"


def merge_master_fields(m, existing_task: Dict[str, Any], generated_fields: Dict[str, Any]) -> Dict[str, Any]:
    """Update only view-owned Taskmaster fields while preserving master-native extensions."""
    merged = dict(existing_task)
    merged.update(generated_fields)
    # Export refreshes planning fields, not the existing master lifecycle.
    # Reopen/complete through the explicit task-status workflow before export.
    if "status" in existing_task:
        merged["status"] = existing_task["status"]
    return merged


def merge_numeric_view_group(m, rows: List[Dict[str, Any]], num_id: int) -> Dict[str, Any]:
    """Merge distinct view rows that intentionally map to one Taskmaster id."""
    if not rows:
        raise ValueError(f"Taskmaster {num_id} has no source rows")
    merged = dict(rows[0])
    source_ids = [str(merged.get("id") or "")]
    for row in rows[1:]:
        source_ids.append(str(row.get("id") or ""))
        merged = m._merge_view_task(merged, row, f"taskmaster:{num_id}", numeric_group=True)
    merged["source_view_ids"] = [value for value in source_ids if value]
    merged["taskmaster_id"] = num_id
    return merged
