"""Build a guarded task-local milestone handoff."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_task_handoff(m, root: Path, *, plan_path: Path, task_id: str, readiness_path: Path, verification_scope_path: Path | None) -> dict[str, Any]:
    plan = m._load(plan_path)
    if not isinstance(plan, dict):
        raise ValueError("change plan must be an object")
    errors = m.validate_change_plan(root, plan)
    if errors:
        raise ValueError("invalid change plan: " + "; ".join(errors))
    readiness = m._load(readiness_path)
    if not isinstance(readiness, dict) or readiness.get("schema_version") != "newrouge.chapter5-readiness.v1":
        raise ValueError("invalid Chapter 5 readiness document")
    if str(readiness.get("task_id") or "") != str(task_id):
        raise ValueError("Chapter 5 readiness task mismatch")
    if not bool(readiness.get("closure_allowed")):
        raise ValueError("Chapter 5 readiness is not closable")
    if (root / "logs/ci/task-generation/source-manifest.v1.json").is_file():
        from chapter5_semantic_reconciliation import load_task_readiness
        ready, current, reason = load_task_readiness(root, task_id)
        if not ready or current != readiness:
            raise ValueError("Chapter 5 readiness is stale: " + reason)
    changes = [
        row for row in plan.get("changes", [])
        if isinstance(row, dict)
        and str(row.get("owner_task_id") or row.get("target_task_id") or "") == str(task_id)
    ]
    if not changes:
        raise ValueError("change plan has no entry owned by this task")
    unresolved = [row for row in changes if str(row.get("action") or "").lower() == "unresolved"]
    if unresolved:
        raise ValueError("task-local change plan remains unresolved")
    if str(readiness.get("task_id") or "") != str(task_id) or not readiness.get("input_fingerprint"):
        raise ValueError("Chapter 5 readiness identity is incomplete")

    handoff = _handoff_document(m, root, plan, plan_path, task_id, readiness, readiness_path, changes)
    if verification_scope_path is not None:
        m._attach_verification_scope(root, handoff, verification_scope_path)
    return handoff


def _handoff_document(m, root, plan, plan_path, task_id, readiness, readiness_path, changes):
    handoff: dict[str, Any] = {
        "schema_version": m.HANDOFF_SCHEMA,
        "task_id": str(task_id),
        "source_identity": dict(plan.get("source_identity") or {}),
        "change_plan_path": plan_path.relative_to(root).as_posix(),
        "change_plan_sha256": m.normalized_file_sha(plan_path),
        "baseline_manifest_path": plan.get("baseline_manifest"),
        "baseline_manifest_sha256": (
            m.normalized_file_sha(root / str(plan["baseline_manifest"])) if plan.get("baseline_manifest") else None
        ),
        "chapter5_readiness_path": readiness_path.relative_to(root).as_posix(),
        "chapter5_readiness_sha256": m._file_sha(readiness_path),
        "chapter5_input_fingerprint": readiness.get("input_fingerprint"),
        "changes": changes,
        "required_regressions": sorted({
            str(test)
            for row in changes
            for test in (row.get("verification") or {}).get("required_regressions", [])
            if str(test).strip()
        }),
        "planned_tests": sorted({
            str(test)
            for row in changes
            for test in (row.get("verification") or {}).get("planned_tests", [])
            if str(test).strip()
        }),
        "manual_obligations": sorted({
            str(test)
            for row in changes
            for test in (row.get("verification") or {}).get("manual_obligations", [])
            if str(test).strip()
        }),
        "baseline_delta": [
            row.get("baseline_delta")
            for row in changes
            if isinstance(row.get("baseline_delta"), dict)
        ],
    }
    return handoff
