"""Entrypoint parity live decision."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _blocked_live_recovery(_owner, rec_res, gate_res, route, route_required):
    pub_rc, blk, norm_stage, inv = _owner._normalize_public_reason(
        ok=False,
        route=route,
        reason_code=rec_res.get("reason_code"),
        return_stage=rec_res.get("return_stage"),
    )
    return {
        "ok": False,
        "admitted": False,
        "route": route,
        "route_required": route_required,
        "reason_code": pub_rc,
        "public_reason_code": pub_rc,
        "reason": str(rec_res.get("reason") or "b_route_gate_blocked"),
        "blocked_by": blk,
        "return_stage": norm_stage,
        "resume_ref": rec_res.get("resume_ref")
        or _owner.ch6_recovery._extract_resume_ref(list(rec_res.get("diagnostics") or [])),
        "applicable_set_digest": rec_res.get("applicable_set_digest")
        or (gate_res or {}).get("applicable_set_digest"),
        "input_set_digest": rec_res.get("input_set_digest") or (gate_res or {}).get("input_set_digest"),
        "scope_ids": sorted(set(rec_res.get("scope_ids") or (gate_res or {}).get("scope_ids") or [])),
        "readiness_invalidated": inv,
        "legacy_a_passthrough": False,
        "diagnostics": list(rec_res.get("diagnostics") or []),
        "gate_result": gate_res,
        "recovery_result": rec_res,
        "task_eligibility": rec_res.get("eligibility") or rec_res.get("task_eligibility"),
    }


def _legacy_live_recovery(_owner, rec_res, gate_res):
    return {
        "ok": True,
        "admitted": True,
        "route": "explicit_not_enabled_a",
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "public_reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "explicit_not_enabled_a",
        "blocked_by": None,
        "return_stage": None,
        "resume_ref": None,
        "applicable_set_digest": None,
        "input_set_digest": None,
        "scope_ids": [],
        "readiness_invalidated": False,
        "legacy_a_passthrough": True,
        "diagnostics": [],
        "gate_result": gate_res,
        "recovery_result": rec_res,
        "task_eligibility": rec_res.get("eligibility") or rec_res.get("task_eligibility"),
    }


def _blocked_live_eligibility(_owner, eligibility, rec_res, gate_res, route, route_required):
    pub_rc, blk, norm_stage, inv = _owner._normalize_public_reason(
        ok=False,
        route=route,
        reason_code=eligibility.get("reason_code"),
        return_stage=eligibility.get("return_stage"),
    )
    return {
        "ok": False,
        "admitted": False,
        "route": route,
        "route_required": route_required,
        "reason_code": pub_rc,
        "public_reason_code": pub_rc,
        "reason": str(eligibility.get("reason") or "task_ineligible"),
        "blocked_by": blk,
        "return_stage": norm_stage,
        "resume_ref": _owner.task_resolver.TRIPLET["master"],
        "applicable_set_digest": (gate_res or {}).get("applicable_set_digest")
        or rec_res.get("applicable_set_digest"),
        "input_set_digest": (gate_res or {}).get("input_set_digest") or rec_res.get("input_set_digest"),
        "scope_ids": sorted(set((gate_res or {}).get("scope_ids") or rec_res.get("scope_ids") or [])),
        "readiness_invalidated": inv,
        "legacy_a_passthrough": False,
        "diagnostics": list(eligibility.get("diagnostics") or []),
        "gate_result": gate_res,
        "recovery_result": rec_res,
        "task_eligibility": eligibility,
    }


def _check_live_transitive_task_eligibility(
    _owner,
    root_path: Path,
    tid: int,
    *,
    gate_res: dict[str, Any] | None,
) -> dict[str, Any]:
    """Check live .taskmaster/tasks/tasks.json target task + multi-hop transitive dependency eligibility."""
    return _owner.ch6_recovery._check_task_and_dependency_eligibility(root_path, tid, gate_res=gate_res)


def _normalize_public_reason(
    _owner,
    *,
    ok: bool,
    route: str,
    reason_code: str | None,
    return_stage: str | None,
    blocked_by: str | None,
) -> tuple[str, str | None, str | None, bool]:
    """Standardize public rejection mapping across all five entrypoints and underlying modules."""
    if ok:
        return _owner.codec.ReasonCode.OK.value, None, None, False
    rc = str(reason_code or _owner.codec.ReasonCode.CONFLICT.value).strip() or _owner.codec.ReasonCode.CONFLICT.value
    rstage = str(return_stage).strip() if return_stage else None
    if not rstage:
        if rc in (_owner.codec.ReasonCode.PENDING.value, _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING.value):
            rstage = "3C"
        else:
            rstage = "5"
    blk = str(blocked_by).strip() if blocked_by else "b_route_chapter6_gate"
    if route == "blocked" and blk not in {"b_route_chapter6_gate", "b_route_defect_routing"}:
        blk = "b_route_chapter6_gate"
    readiness_invalidated = rc in {
        _owner.codec.ReasonCode.INPUT_STALE.value,
        _owner.codec.ReasonCode.DIGEST_MISMATCH.value,
        _owner.codec.ReasonCode.MAPPING_MISMATCH.value,
        _owner.codec.ReasonCode.FILE_NOT_FOUND.value,
        _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD.value,
        _owner.codec.ReasonCode.CONFLICT.value,
        _owner.codec.ReasonCode.PENDING.value,
        _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING.value,
        _owner.codec.ReasonCode.SEMANTIC_ERROR.value,
        _owner.codec.ReasonCode.UNPUBLISHED.value,
        _owner.codec.ReasonCode.UNKNOWN_ENTITY.value,
        _owner.codec.ReasonCode.UNKNOWN_FIELD.value,
        _owner.codec.ReasonCode.INVALID_REFERENCE.value,
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE.value,
        _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        _owner.codec.ReasonCode.REVISION_MISMATCH.value,
        _owner.codec.ReasonCode.FILE_CHANGED.value,
        _owner.codec.ReasonCode.PATH_UNPROVABLE.value,
        _owner.codec.ReasonCode.UNSAFE_PATH.value,
        _owner.codec.ReasonCode.DUPLICATE_OWNER.value,
        _owner.codec.ReasonCode.INVALID_JSON.value,
        _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED.value,
        _owner.codec.ReasonCode.SCHEMA_MISMATCH.value,
        _owner.codec.ReasonCode.UNKNOWN_SCHEMA.value,
    }
    return rc, blk, rstage, readiness_invalidated
