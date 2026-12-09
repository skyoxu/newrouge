"""Revocation enforcement."""

from __future__ import annotations

from _b_route_a_revocation_revocation_direct_enforcement import _check_revoked_gate_and_entrypoint_parity
from _b_route_a_revocation_revocation_direct_enforcement import _check_revoked_operation_routes_and_read_aliases
from pathlib import Path
from typing import Any


def _report_absent_legacy_a_task(_owner, root_path, before_snap, checks, diagnostics, b_task_id):
    diagnostics.append(_owner._diag(
        _owner.codec.ReasonCode.UNKNOWN_ENTITY,
        _owner.codec.Stage.BUNDLE,
        "legacy_a_sample_task",
        "existing legacy-A historical task ID",
        None,
        _owner.ORIGINS_PATH,
    ))
    return {
        "ok": False,
        "legacy_a_task_id": None,
        "b_task_id": b_task_id,
        "checks": checks,
        "diagnostics": diagnostics,
        "protected_files_unchanged": _owner._protected_state_snapshot(root_path) == before_snap,
    }


def _verify_planning_and_historical_visibility(_owner, root_path, sample_a, checks, b_task_id):
    page_write = _owner.planning_page.execute_planning_page_action(
        root_path,
        {"action": "chapter6", "sub_action": "execute", "task_id": sample_a},
    )
    page_delegate = page_write.get("result") if isinstance(page_write.get("result"), dict) else {}
    page_blocked = (not page_write.get("ok")) or (not page_delegate.get("execution_allowed", False))
    checks["planning_page_rejects_a_write"] = {
        "ok": page_blocked,
        "page_ok": page_write.get("ok"),
        "delegate_route": page_delegate.get("route"),
    }

    # 5. Historical read-only inspection stays intact for legacy A task and Knowledge projection.
    checks["historical_readonly_origin_preserved"] = _owner._verify_historical_origin_readonly(
        root_path, sample_a, post_code_cleanup=False, expect_revoked_policy=True,
    )
    proj = _owner.knowledge_projection.build_b_route_knowledge_projection(
        root_path, mode="workspace_preview", compute_impact=False,
    )
    checks["historical_knowledge_projection_preserved"] = {
        "ok": bool(proj.get("ok")),
        "schema_version": proj.get("schema_version"),
    }

    # 6. B-origin task remains unaffected and routed to B.
    orig_b = _owner.task_resolver.resolve_task_origin(root_path, b_task_id, operation="run-single-task-chapter6")
    checks["b_origin_preserved"] = {
        "ok": bool(orig_b.get("ok") and orig_b.get("route") == "B"),
        "task_id": b_task_id,
        "route": orig_b.get("route"),
    }


def _summarize_revocation_enforcement(
    _owner, root_path, before_snap, sample_a, checks, diagnostics, b_task_id,
):
    unchanged = _owner._protected_state_snapshot(root_path) == before_snap
    for name, item in checks.items():
        if not item.get("ok"):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                name,
                "post-revocation enforcement check passed",
                item,
                _owner.POLICY_PATH,
            ))

    return {
        "ok": all(bool(item.get("ok")) for item in checks.values()) and unchanged,
        "legacy_a_task_id": sample_a,
        "b_task_id": b_task_id,
        "checks": checks,
        "protected_files_unchanged": unchanged,
        "diagnostics": diagnostics,
    }


def verify_post_revocation_enforcement(_owner, root: Path | str, *, legacy_a_task_id: int | None, b_task_id: int) -> dict[str, Any]:
    """Read-only verification that all real write entrypoints reject A writes while keeping B & historical reads intact."""
    root_path = _owner.observability._validate_root(root)
    before_snap = _owner._protected_state_snapshot(root_path)
    sample_a = legacy_a_task_id if legacy_a_task_id is not None else _owner._pick_sample_legacy_a_task_id(root_path)
    checks: dict[str, _owner.Any] = {}
    diagnostics: list[dict[str, _owner.Any]] = []

    if sample_a is None:
        return _report_absent_legacy_a_task(_owner, root_path, before_snap, checks, diagnostics, b_task_id)

    # 1. Task origin resolver rejects write ops with explicit a_write_allowed=False while read-only aliases stay readable.
    _check_revoked_operation_routes_and_read_aliases(_owner, root_path, sample_a, checks)

    # 2. Chapter 6 unified gate & status write guard reject A write execution (including operation=None).
    _check_revoked_gate_and_entrypoint_parity(_owner, root_path, sample_a, checks)

    # 4. Planning page execute rejects A write execution.
    _verify_planning_and_historical_visibility(_owner, root_path, sample_a, checks, b_task_id)

    return _summarize_revocation_enforcement(
        _owner, root_path, before_snap, sample_a, checks, diagnostics, b_task_id,
    )
