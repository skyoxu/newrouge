"""Entrypoint parity manifest gate."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _preflight_manifest_governance(_owner, root_path, norm_manifest, started):
    pending_pre = _owner.ch6_recovery._inspect_pending_and_post_edits(root_path, 0)
    if pending_pre.get("blocked"):
        pub_rc, blk, norm_stage, inv = _owner._normalize_public_reason(
            ok=False,
            route="blocked",
            reason_code=pending_pre.get("reason_code"),
            return_stage=pending_pre.get("return_stage") or "3C",
        )
        return {
            "schema_version": _owner.RUNTIME_GATE_SCHEMA,
            "ok": False,
            "admitted": False,
            "legacy_a_passthrough": False,
            "route": "blocked",
            "manifest_path": norm_manifest,
            "reason_code": pub_rc,
            "public_reason_code": pub_rc,
            "reason": str(pending_pre.get("reason") or "pending_journal"),
            "blocked_by": blk,
            "return_stage": norm_stage,
            "resume_ref": pending_pre.get("resume_ref"),
            "readiness_invalidated": inv,
            "gated_task_ids": [],
            "scope_ids": [],
            "diagnostics": list(pending_pre.get("diagnostics") or []),
            "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
            **_owner.INVARIANT_FLAGS,
        }

    presence = _owner.ch6_gate.detect_b_route_presence(root_path, None)
    has_b_markers = bool(
        presence.get("has_b_traces")
        or presence.get("capability_apply_pending")
        or presence.get("pending_journals")
        or presence.get("na_labels")
        or presence.get("has_lease_env")
    )
    if not has_b_markers:
        return {
            "schema_version": _owner.RUNTIME_GATE_SCHEMA,
            "ok": True,
            "admitted": True,
            "legacy_a_passthrough": True,
            "route": "explicit_not_enabled_a",
            "manifest_path": norm_manifest,
            "reason_code": _owner.codec.ReasonCode.OK.value,
            "public_reason_code": _owner.codec.ReasonCode.OK.value,
            "reason": "explicit_not_enabled_a",
            "blocked_by": None,
            "return_stage": None,
            "gated_task_ids": [],
            "scope_ids": [],
            "diagnostics": [],
            "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
            **_owner.INVARIANT_FLAGS,
        }
    return None


def _check_selected_manifest_path(_owner, root_path, norm_manifest, started):
    try:
        if not norm_manifest:
            raise ValueError("empty manifest_path")
        mfile = _owner.inventory.safe_input(root_path, norm_manifest, allow_logs=False)
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        d = _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=norm_manifest or "manifest",
            expected="repository-contained MVG manifest path",
            actual=str(exc),
            resume_ref=norm_manifest or None,
        )
        return {
            "schema_version": _owner.RUNTIME_GATE_SCHEMA,
            "ok": False,
            "admitted": False,
            "legacy_a_passthrough": False,
            "route": "blocked",
            "manifest_path": norm_manifest,
            "reason_code": d["reason_code"],
            "public_reason_code": d["reason_code"],
            "reason": "unsafe_manifest_path",
            "blocked_by": "b_route_chapter6_gate",
            "return_stage": "5",
            "resume_ref": norm_manifest or None,
            "gated_task_ids": [],
            "scope_ids": [],
            "diagnostics": [d],
            "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
            **_owner.INVARIANT_FLAGS,
        }
    if not mfile.is_file():
        d = _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            stage=_owner.codec.Stage.PATH,
            entity_id=norm_manifest,
            expected=norm_manifest,
            actual={"exists": False, "return_stage": "5"},
            resume_ref=norm_manifest,
        )
        return {
            "schema_version": _owner.RUNTIME_GATE_SCHEMA,
            "ok": False,
            "admitted": False,
            "legacy_a_passthrough": False,
            "route": "blocked",
            "manifest_path": norm_manifest,
            "reason_code": d["reason_code"],
            "public_reason_code": d["reason_code"],
            "reason": "bound_mvg_manifest_missing",
            "blocked_by": "b_route_chapter6_gate",
            "return_stage": "5",
            "resume_ref": norm_manifest,
            "gated_task_ids": [],
            "scope_ids": [],
            "diagnostics": [d],
            "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
            **_owner.INVARIANT_FLAGS,
        }
    return None


def _reject_manifest_origin(_owner, origin_diag, norm_manifest, started):
    rstage = _owner.ch6_gate._extract_return_stage_from_diag(origin_diag, default="3C")
    return {
        "schema_version": _owner.RUNTIME_GATE_SCHEMA,
        "ok": False,
        "admitted": False,
        "legacy_a_passthrough": False,
        "route": "blocked",
        "manifest_path": norm_manifest,
        "reason_code": origin_diag["reason_code"],
        "public_reason_code": origin_diag["reason_code"],
        "reason": "origins_or_manifest_binding_invalid",
        "blocked_by": "b_route_chapter6_gate",
        "return_stage": rstage,
        "resume_ref": origin_diag.get("resume_ref"),
        "gated_task_ids": [],
        "scope_ids": [],
        "diagnostics": [origin_diag],
        "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
        **_owner.INVARIANT_FLAGS,
    }


def enforce_mvg_manifest_gate(
    _owner,
    root: Path | str,
    manifest_path: str,
    *,
    consumer: str,
) -> dict[str, Any]:
    """Pre-effect B-route gate for POST /api/knowledge/mvg-run before latest.json or Godot launch."""
    started = _owner.time.monotonic()
    root_path = _owner.task_resolver._validate_root(Path(root))
    norm_manifest = _owner._norm_rel(manifest_path)

    rejection = _preflight_manifest_governance(_owner, root_path, norm_manifest, started)
    if rejection is not None:
        return rejection
    rejection = _check_selected_manifest_path(_owner, root_path, norm_manifest, started)
    if rejection is not None:
        return rejection

    tids, origin_diag = _owner._collect_b_route_tasks_for_manifest(root_path, norm_manifest)
    if origin_diag is not None:
        return _reject_manifest_origin(_owner, origin_diag, norm_manifest, started)

    gate_check = _owner.enforce_runtime_task_gate(root_path, tids, mode="main", consumer=consumer)
    gate_check["manifest_path"] = norm_manifest
    return gate_check
