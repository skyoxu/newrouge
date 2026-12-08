"""Task preview preview output."""

from __future__ import annotations

from typing import Any


def _initial_task_change_preview(_owner, plan_id, scope_id, audit_ref, diagnostics):
    result: dict[str, Any] = {
        "schema_version": _owner.SCHEMA,
        "ok": False,
        "stable": False,
        "plan_id": plan_id,
        "scope_id": scope_id,
        "audit_ref": audit_ref,
        "authorization": dict(_owner.AUTHORIZATION),
        "old_done_satisfies_new_obligations": False,
        "permanent_task_ids_allocated": False,
        "source_audit": None,
        "protection": None,
        "manifest_baseline": None,
        "requirement_accounting": None,
        "reuse_inventory": None,
        "view_deltas": {"back": [], "gameplay": []},
        "binding_preview": None,
        "origins_preview": None,
        "schema_compatibility": None,
        "diagnostics": diagnostics,
        "observations": [],
        "preview_digest": None,
    }
    return result


def _finalize_preview_digest(_owner, result, diagnostics, drift_diags, obs):
    diagnostics.extend(drift_diags)
    result["stable"] = not drift_diags and not any(
        d["reason_code"] == _owner.codec.ReasonCode.FILE_CHANGED.value for d in diagnostics
    )
    result["observations"] = obs.identities() if obs is not None else []
    result["ok"] = (not diagnostics) and result["stable"]

    # Deterministic preview_digest strictly excludes timestamps and run-specific report_path.
    digest_payload = {
        key: result[key]
        for key in (
            "schema_version",
            "ok",
            "stable",
            "plan_id",
            "scope_id",
            "audit_ref",
            "authorization",
            "old_done_satisfies_new_obligations",
            "permanent_task_ids_allocated",
            "source_audit",
            "protection",
            "manifest_baseline",
            "requirement_accounting",
            "reuse_inventory",
            "view_deltas",
            "binding_preview",
            "origins_preview",
            "schema_compatibility",
            "diagnostics",
            "observations",
        )
    }
    result["preview_digest"] = _owner.codec.canonical_digest(digest_payload)
    return result
