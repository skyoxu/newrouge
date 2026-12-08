"""Verification scope obligation shape."""

from __future__ import annotations

from typing import Any


def _status_for(_owner, tier: str, evidence: str) -> str:
    if tier == "out_of_scope_future":
        return "tracked_future"
    if evidence == "ready":
        return "ready_to_execute"
    if evidence == "manual":
        return "manual_required"
    if evidence == "unimplemented":
        return "pending" if tier == "current_new" else "blocked"
    return "blocked"


def _make_obligation(
    _owner, *, oid: str, tier: str, evidence: str, kind: str, level: str, flow_ids: Iterable[str],
    requirement_ids: Iterable[str], task_ids: Iterable[int], test_ids: Iterable[str],
    ov_refs: Iterable[str], owner: dict, authority: dict, reasons: Iterable[str],
    missing: Iterable[str], evidence_digest: str, extra: dict | None,
) -> dict[str, Any]:
    rec = {
        "obligation_id": oid,
        "tier": tier,
        "status": _owner._status_for(tier, evidence),
        "blocking_current_delivery": tier in _owner.CURRENT_TIERS,
        "immediate_execution_required": tier in _owner.CURRENT_TIERS,
        "flow_ids": _owner._strings(flow_ids),
        "requirement_ids": _owner._strings(requirement_ids),
        "task_ids": sorted({int(t) for t in task_ids}),
        "test_ids": _owner._strings(test_ids),
        "other_verification_refs": _owner._strings(ov_refs),
        "semantic_owner": owner,
        "execution_kind": kind if tier in _owner.CURRENT_TIERS else "future_followup",
        "evidence_level": level,
        "follow_up_responsibilities": list(_owner.FUTURE_FOLLOW_UP) if tier == "out_of_scope_future" else [],
        "source_authority": authority,
        "claimed_passed": False,
        "classification_reasons": _owner._strings(reasons),
        "missing_targets": _owner._strings(missing),
        "input_fingerprint": "",
    }
    rec["_evidence"] = evidence
    rec["_base_kind"] = kind
    rec["_evidence_digest"] = evidence_digest
    rec["_extra"] = extra or {}
    return rec


def _authority(_owner, ctx: _Ctx, plan_id: str | None, manifest_rel: str | None) -> dict[str, Any]:
    plan = ctx.plans.get(plan_id) if plan_id else None
    binding = ctx.bindings.get(plan_id) if plan_id else None
    manifest = ctx.manifests.get(manifest_rel) if manifest_rel else None
    return {
        "plan_id": plan_id,
        "plan_revision": plan["revision"] if plan else None,
        "binding_revision": binding["binding_revision"] if binding else None,
        "manifest_id": manifest["mvg_id"] if manifest else None,
        "manifest_sha256": manifest["sha256"] if manifest else None,
    }
