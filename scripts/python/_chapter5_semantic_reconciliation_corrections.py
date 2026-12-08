"""Apply explicitly allowed task corrections and resolve evidence paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def apply_task_corrections(
    m,
    root: Path,
    task_id: str,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
    decisions: dict[str, Any],
) -> list[str]:
    if readiness.get("closure_allowed") is not True:
        raise ValueError("cannot apply Chapter 5 task corrections while readiness is blocked")
    changed: list[str] = []
    final_dependencies = [
        m._canonical_task_id(value)
        for value in reconciliation.get("final_dependencies", [])
        if m._canonical_task_id(value)
    ]
    task_rows = m._load_task_rows(root)
    _scoped, _global, master_to_view, master_ids, identity_errors = m._task_dependency_maps(task_rows)
    if identity_errors:
        raise ValueError("cannot apply dependency corrections with ambiguous task identity: " + ",".join(identity_errors))
    for dep in final_dependencies:
        if dep not in master_ids:
            raise ValueError(f"cannot apply unknown dependency Taskmaster id: {dep}")

    for view_path in m.DEFAULT_TASK_VIEWS:
        path = root / view_path
        payload = m._load_json(path, [])
        if not isinstance(payload, list):
            continue
        view = view_path.stem
        dirty = False
        for row in payload:
            if not isinstance(row, dict):
                continue
            row_id = m._canonical_task_id(
                row.get("taskmaster_id") if row.get("taskmaster_id") is not None else row.get("id")
            )
            if row_id != str(task_id):
                continue
            rendered_dependencies: list[str] = []
            for dep in final_dependencies:
                rendered = master_to_view.get((view, dep))
                if not rendered:
                    raise ValueError(
                        f"cannot render dependency {dep} in {view}; cross-view dependency is unsupported"
                    )
                rendered_dependencies.append(rendered)
            row["depends_on"] = rendered_dependencies
            row["dependency_status"] = "chapter5_stabilized"
            row["dependency_decisions"] = reconciliation.get("dependency_corrections", [])
            row["overlap_reviews"] = reconciliation.get("overlap_reviews", [])
            row["acceptance_semantic_links"] = decisions.get("acceptance_links", [])
            row["chapter5_readiness"] = readiness.get("readiness")
            dirty = True
        if dirty:
            m._write_json(path, payload)
            changed.append(view_path.as_posix())
    master_path = root / ".taskmaster/tasks/tasks.json"
    master_payload = m._load_json(master_path, {})
    master_tasks: list[dict[str, Any]] = []
    if isinstance(master_payload, dict):
        if isinstance(master_payload.get("master"), dict) and isinstance(master_payload["master"].get("tasks"), list):
            master_tasks = master_payload["master"]["tasks"]
        elif isinstance(master_payload.get("tasks"), list):
            master_tasks = master_payload["tasks"]
    elif isinstance(master_payload, list):
        master_tasks = master_payload
    master_dirty = False
    for row in master_tasks:
        if not isinstance(row, dict) or m._canonical_task_id(row.get("id")) != str(task_id):
            continue
        row["dependencies"] = [int(dep) if dep.isdigit() else dep for dep in final_dependencies]
        master_dirty = True
    if master_dirty:
        m._write_json(master_path, master_payload)
        changed.append(".taskmaster/tasks/tasks.json")
    return changed


def readiness_path_for_task(m, root: Path, task_id: str) -> Path:
    return root / m.DEFAULT_READINESS_DIR / f"task-{m._canonical_task_id(task_id)}.json"


def reconciliation_path_for_task(m, root: Path, task_id: str) -> Path:
    return root / m.DEFAULT_RECONCILIATION_DIR / f"task-{m._canonical_task_id(task_id)}.json"


def _maybe_b_route_readiness_module(m):
    try:
        import _b_route_chapter5_readiness as b_ch5
        return b_ch5
    except ImportError:
        return None
