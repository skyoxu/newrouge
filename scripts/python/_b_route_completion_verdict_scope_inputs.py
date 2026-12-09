"""Completion verdict scope inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_master_tasks(_owner, root: Path) -> dict[int, dict[str, Any]]:
    tasks_path = root / ".taskmaster/tasks/tasks.json"
    if not tasks_path.is_file():
        return {}
    _owner._check_no_reparse_chain(tasks_path, root, ".taskmaster/tasks/tasks.json")
    doc = _owner.codec.strict_json_loads(tasks_path.read_bytes())
    if not isinstance(doc, dict) or not isinstance(doc.get("master"), dict):
        raise _owner._err(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            _owner.codec.Stage.SCHEMA,
            ".taskmaster/tasks/tasks.json",
            "valid tasks.json with master.tasks list",
            type(doc).__name__,
            ".taskmaster/tasks/tasks.json",
        )
    rows = doc["master"].get("tasks")
    if not isinstance(rows, list):
        raise _owner._err(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            _owner.codec.Stage.SCHEMA,
            ".taskmaster/tasks/tasks.json",
            "master.tasks list",
            type(rows).__name__,
            ".taskmaster/tasks/tasks.json",
        )
    out: dict[int, dict[str, Any]] = {}
    for row in rows:
        if isinstance(row, dict) and type(row.get("id")) is int:
            out[row["id"]] = row
    return out


def _load_task_test_refs(_owner, root: Path) -> dict[int, set[str]]:
    refs: dict[int, set[str]] = {}
    for rel in (".taskmaster/tasks/tasks_back.json", ".taskmaster/tasks/tasks_gameplay.json"):
        p = root / rel
        if not p.is_file():
            continue
        _owner._check_no_reparse_chain(p, root, rel)
        rows = _owner.codec.strict_json_loads(p.read_bytes())
        if not isinstance(rows, list):
            raise _owner._err(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                _owner.codec.Stage.SCHEMA,
                rel,
                "list of task view objects",
                type(rows).__name__,
                rel,
            )
        for row in rows:
            if not isinstance(row, dict):
                continue
            tid = row.get("taskmaster_id")
            if type(tid) is not int:
                continue
            slot = refs.setdefault(tid, set())
            for tr in row.get("test_refs") or []:
                if isinstance(tr, str) and tr.strip():
                    slot.add(tr.strip().replace("\\", "/"))
    return refs


def _load_committed_plans_and_bindings(_owner, root: Path) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    plans: dict[str, dict[str, Any]] = {}
    bindings: dict[str, dict[str, Any]] = {}
    catalog_rel = "docs/planning/b-route/catalog.v1.json"
    catalog_path = root / catalog_rel
    if not catalog_path.is_file():
        return plans, bindings
    _owner._check_no_reparse_chain(catalog_path, root, catalog_rel)
    cat = _owner.codec.strict_json_loads(catalog_path.read_bytes())
    if not isinstance(cat, dict):
        raise _owner._err(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            _owner.codec.Stage.SCHEMA,
            catalog_rel,
            "JSON object for B-route catalog",
            type(cat).__name__,
            catalog_rel,
        )
    seen_paths: set[str] = set()
    for head in cat.get("scope_heads") or []:
        if not isinstance(head, dict):
            raise _owner._err(
                _owner.codec.ReasonCode.INVALID_TYPE,
                _owner.codec.Stage.SCHEMA,
                catalog_rel,
                "scope_heads object entry",
                type(head).__name__,
                catalog_rel,
            )
        for key in ("plan_refs", "binding_refs"):
            for ref in head.get(key) or []:
                if not isinstance(ref, dict):
                    raise _owner._err(
                        _owner.codec.ReasonCode.INVALID_TYPE,
                        _owner.codec.Stage.SCHEMA,
                        catalog_rel,
                        f"{key} reference object",
                        type(ref).__name__,
                        catalog_rel,
                    )
                p = ref.get("path")
                if not isinstance(p, str) or not p.strip():
                    raise _owner._err(
                        _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                        _owner.codec.Stage.SCHEMA,
                        catalog_rel,
                        f"nonempty {key}.path",
                        p,
                        catalog_rel,
                    )
                if p in seen_paths:
                    continue
                seen_paths.add(p)
                doc, _, rel = _owner._load_strict_json(root, p, label=key, allow_logs=False)
                sv = doc.get("schema_version")
                if sv == "newrouge.b-route-plan.v1" and isinstance(doc.get("plan_id"), str):
                    plans[doc["plan_id"]] = {"path": rel, "doc": doc}
                elif sv == "newrouge.b-route-binding.v1" and isinstance(doc.get("plan_id"), str):
                    bindings[doc["plan_id"]] = {"path": rel, "doc": doc}
    return plans, bindings
