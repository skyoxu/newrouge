"""Entrypoint parity runtime task gate."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_runtime_gate_response as _runtime_gate_response
import _b_route_entrypoint_parity_runtime_task_decisions as _runtime_task_decisions


def _parse_runtime_task_selection(_owner, task_ids, mode, started):
    try:
        parsed_tids = [_owner.ch6_gate.parse_strict_task_id(raw_id) for raw_id in task_ids]
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        return None, {
            "schema_version": _owner.RUNTIME_GATE_SCHEMA,
            "ok": False,
            "admitted": False,
            "legacy_a_passthrough": False,
            "route": "blocked",
            "mode": mode,
            "reason_code": d["reason_code"],
            "public_reason_code": d["reason_code"],
            "reason": f"invalid_task_id:{d['reason_code']}",
            "blocked_by": "b_route_chapter6_gate",
            "return_stage": "3C",
            "gated_task_ids": [],
            "scope_ids": [],
            "per_task": [],
            "diagnostics": [d],
            "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
            **_owner.INVARIANT_FLAGS,
        }
    return parsed_tids, None


def _reject_pending_runtime_operations(_owner, root_path, parsed_tids, mode, started):
    cand_scopes: set[str] | None = None
    if parsed_tids:
        union_cand: set[str] = set()
        all_resolved = True
        for ptid in parsed_tids:
            ts = _owner.ch6_recovery._resolve_candidate_task_scopes(root_path, ptid, "implement")
            if ts is None:
                all_resolved = False
                break
            union_cand.update(ts)
        if all_resolved:
            cand_scopes = union_cand
    pending_pre = _owner.ch6_recovery._inspect_pending_and_post_edits(
        root_path,
        parsed_tids[0] if len(parsed_tids) == 1 else 0,
        scope_ids=cand_scopes,
    )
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
            "mode": mode,
            "reason_code": pub_rc,
            "public_reason_code": pub_rc,
            "reason": str(pending_pre.get("reason") or "pending_journal"),
            "blocked_by": blk,
            "return_stage": norm_stage,
            "resume_ref": pending_pre.get("resume_ref"),
            "readiness_invalidated": inv,
            "gated_task_ids": [],
            "scope_ids": [],
            "per_task": [],
            "diagnostics": list(pending_pre.get("diagnostics") or []),
            "metrics": {"active_elapsed_seconds": round(max(0.0, _owner.time.monotonic() - started), 6)},
            **_owner.INVARIANT_FLAGS,
        }
    return None


def _detect_runtime_task_governance(_owner, root_path, parsed_tids):
    presence = _owner.ch6_gate.detect_b_route_presence(root_path, None)
    per_task_presences = [_owner.ch6_gate.detect_b_route_presence(root_path, tid) for tid in parsed_tids]
    should_enforce = bool(presence.get("should_enforce_gate")) or any(
        bool(p.get("should_enforce_gate")) for p in per_task_presences
    )
    has_b_markers = bool(
        presence.get("has_b_traces")
        or presence.get("capability_apply_pending")
        or presence.get("pending_journals")
        or presence.get("na_labels")
        or presence.get("has_lease_env")
        or any(
            p.get("has_b_traces") or p.get("na_labels") or p.get("pending_journals") or p.get("capability_apply_pending")
            for p in per_task_presences
        )
    )
    return should_enforce, has_b_markers


def enforce_runtime_task_gate(
    _owner,
    root: Path | str,
    task_ids: list[int | str] | tuple[int | str, ...],
    *,
    mode: str,
    consumer: str,
) -> dict[str, Any]:
    """Live pre-flight gate invoked by project_health_runtime.py BEFORE snapshot or Godot launch."""
    started = _owner.time.monotonic()
    root_path = _owner.task_resolver._validate_root(Path(root))
    parsed_tids, rejection = _parse_runtime_task_selection(_owner, task_ids, mode, started)
    if rejection is not None:
        return rejection
    rejection = _reject_pending_runtime_operations(_owner, root_path, parsed_tids, mode, started)
    if rejection is not None:
        return rejection
    should_enforce, has_b_markers = _detect_runtime_task_governance(_owner, root_path, parsed_tids)
    if not should_enforce:
        return _runtime_gate_response._runtime_legacy_passthrough(_owner, mode, started)
    if not parsed_tids:
        if has_b_markers:
            return _runtime_gate_response._reject_empty_runtime_task_selection(_owner, mode, started)
        return _runtime_gate_response._runtime_legacy_passthrough(_owner, mode, started)
    return _runtime_task_decisions._evaluate_runtime_task_selection(_owner, root_path, parsed_tids, mode, consumer, has_b_markers, started)
