"""Collect semantic nodes, identity, and task acceptance facts."""

from __future__ import annotations

from typing import Any


def _sha256(m, data: bytes) -> str:
    return m.hashlib.sha256(data).hexdigest()


def _rows(m, value: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    if isinstance(value, dict):
        for key in keys:
            rows = value.get(key)
            if isinstance(rows, list):
                return [row for row in rows if isinstance(row, dict)]
    return []


def _identity(m, kind: str, revision: str | None, authority_ref: str | None) -> dict[str, Any]:
    result = {"kind": kind, "revision": revision}
    if authority_ref:
        result["authority_ref"] = authority_ref
    return result


def unavailable_topology(m, kind: str, revision: str | None, reason: str, authority_ref: str | None) -> dict[str, Any]:
    return {
        "schema_version": "newrouge.semantic-topology-view.v1",
        "available": False,
        "fresh": False,
        "identity": m._identity(kind, revision, authority_ref),
        "status": "legacy_unmapped",
        "reason": reason,
        "nodes": {
            "source_blocks": [],
            "requirements": [],
            "capabilities": [],
            "tasks": [],
            "acceptance": [],
        },
        "edges": [],
        "task_trace": {},
        "summary": {
            "source_blocks": 0,
            "delivery_requirements": 0,
            "requirements_with_sink": 0,
            "tasks_with_semantic_refs": 0,
            "acceptance_with_semantic_origin": 0,
            "orphan_requirements": 0,
            "unresolved_requirements": 0,
        },
        "problems": [],
    }


def _node_id(m, kind: str, row: dict[str, Any]) -> str | None:
    candidates = {
        "source_block": ("block_id", "source_block_id", "id"),
        "requirement": ("requirement_id", "semantic_id", "id"),
        "capability": ("capability_id", "id"),
        "task": ("task_id", "taskmaster_id", "id"),
        "acceptance": ("acceptance_id", "anchor", "id"),
    }
    for key in candidates.get(kind, ("id",)):
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return None


def _edge_endpoint(m, edge: dict[str, Any], side: str) -> tuple[str | None, str | None]:
    nested = edge.get(side)
    if isinstance(nested, dict):
        kind = nested.get("type") or nested.get("kind")
        value = nested.get("id")
        return (str(kind) if kind else None, str(value) if value is not None else None)
    kind = edge.get(f"{side}_type") or edge.get(f"{side}_kind")
    value = edge.get(f"{side}_id")
    if value is None:
        value = edge.get(side)
    return (str(kind) if kind else None, str(value) if value is not None else None)


def _task_rows(m, task_details: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for detail in task_details or []:
        task = detail.get("task") if isinstance(detail.get("task"), dict) else {}
        task_id = task.get("id")
        if task_id is None:
            continue
        rows.append({
            "task_id": str(task_id),
            "title": task.get("title"),
            "status": task.get("status"),
            "semantic_refs": task.get("semantic_refs", task.get("requirement_ids", [])),
            "capability_refs": task.get("capability_refs", []),
            "overlay_requirement_refs": task.get("overlay_requirement_refs", {}),
            "contract_requirement_refs": task.get("contract_requirement_refs", {}),
        })
    return rows


def _acceptance_rows(m, task_details: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Project existing task-view acceptance authority into stable read-only nodes."""
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for detail in task_details or []:
        task = detail.get("task") if isinstance(detail.get("task"), dict) else {}
        task_id = task.get("id")
        if task_id is None:
            continue
        mappings = detail.get("mappings") if isinstance(detail.get("mappings"), dict) else {}
        for view_name, rows in mappings.items():
            if view_name not in {"tasks_back", "tasks_gameplay"} or not isinstance(rows, list):
                continue
            source_path = f".taskmaster/tasks/{view_name}.json"
            for row in rows:
                if not isinstance(row, dict):
                    continue
                values = row.get("acceptance", [])
                if not isinstance(values, list):
                    continue
                for index, value in enumerate(values, 1):
                    if not isinstance(value, str) or not value.strip():
                        continue
                    statement = value.strip()
                    key = (str(task_id), statement)
                    digest = m.hashlib.sha256(
                        (str(task_id) + "\0" + statement).encode("utf-8")
                    ).hexdigest()[:12]
                    node = by_key.setdefault(key, {
                        "acceptance_id": f"AC-T{task_id}-{digest}",
                        "task_id": str(task_id),
                        "statement": statement,
                        "source_views": [],
                        "source_paths": [],
                        "source_indexes": [],
                        "topology_origin": "unmapped",
                    })
                    if view_name not in node["source_views"]:
                        node["source_views"].append(view_name)
                    if source_path not in node["source_paths"]:
                        node["source_paths"].append(source_path)
                    marker = {"view": view_name, "index": index}
                    if marker not in node["source_indexes"]:
                        node["source_indexes"].append(marker)
    return sorted(by_key.values(), key=lambda row: (row["task_id"], row["acceptance_id"]))


def _sha_field(m, value: Any) -> bool:
    if not isinstance(value, str):
        return False
    raw = value.removeprefix("sha256:")
    return len(raw) == 64 and all(ch in "0123456789abcdef" for ch in raw)
