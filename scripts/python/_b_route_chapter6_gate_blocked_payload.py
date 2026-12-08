"""Chapter6 gate blocked payload."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _blocked_result(
    _owner, *, task_id: int | None, operation: str | None, consumer: str, lock_mode: str,
    route: str, reason_code: str, reason: str, return_stage: str,
    diagnostics: list[dict[str, Any]], started: float, route_required: str | None,
    extra: dict[str, Any] | None,
) -> dict[str, Any]:
    elapsed = round(max(0.0, _owner.time.monotonic() - started), 6)
    resolved_route_required = route_required if route_required is not None else ("B" if route == "B" else None)
    payload: dict[str, Any] = {
        "schema_version": _owner.SCHEMA,
        "ok": False,
        "stable": True,
        "execution_allowed": False,
        "task_id": task_id,
        "operation": operation,
        "consumer": consumer,
        "route": route,
        "route_required": resolved_route_required,
        "legacy_a_passthrough": False,
        "reason_code": reason_code,
        "reason": reason,
        "return_stage": return_stage if return_stage in _owner.STAGE_RANK else "5",
        "lock_mode": lock_mode,
        "uses_global_writer_lock": False,
        "input_set_digest": None,
        "applicable_set_digest": None,
        "scope_ids": [],
        "plan_refs": [],
        "binding_refs": [],
        "readiness": None,
        "closure_allowed": False,
        "requires_chapter6_reverification": False,
        "old_done_covers_new_obligations": False,
        "self_done_required": False,
        "stage5_summary": None,
        "readiness_path": None,
        "reconciliation_path": None,
        "reconciliation_sha256": None,
        "milestone_handoff_paths": [],
        "metrics": {
            "active_elapsed_seconds": elapsed,
            "model_invocation_count": 0,
            "reused": False,
        },
        "diagnostics": diagnostics,
        "report_path": None,
        **_owner.INVARIANT_FLAGS,
    }
    if extra:
        payload.update(extra)
    payload["runtime_verified"] = False
    payload["default_b_enabled"] = False
    payload["uses_global_writer_lock"] = False
    return payload


def _check_orphan_b_readiness_markers(_owner, root_path: Path, tid: int) -> dict[str, Any] | None:
    """Return a Diagnostic dict if orphan B-route readiness/reconciliation markers exist for tid."""
    checks = [
        root_path / _owner.ch5_b.DEFAULT_READINESS_DIR / f"task-{tid}.json",
        root_path / _owner.ch5_b.DEFAULT_RECONCILIATION_DIR / f"task-{tid}.json",
    ]
    for path in checks:
        if not path.is_file():
            continue
        doc = _owner._preview_json(path)
        if _owner.ch5_b._artifact_has_b_route_marker(doc):
            rel = path.relative_to(root_path).as_posix()
            return _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(tid),
                expected="zero orphan B-route readiness/reconciliation markers on A route",
                actual={"orphan_b_marker": rel, "return_stage": "5"},
                resume_ref=rel,
            )
    return None
