"""Input set closure plan index."""

from __future__ import annotations

from typing import Any


def _resolve_active_flow_owner(_owner, fid, resume_ref, owners_map, entity_id, _load_plan):
    owner = owners_map.get(("flow", fid))
    if owner is None:
        _owner._fail(
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="catalog definition_owner for flow",
            actual=fid,
            resume_ref=resume_ref,
        )
    owner_plan = _load_plan(owner["plan_ref"])
    flow_def = next((f for f in owner_plan["definitions"]["flows"] if f["id"] == fid), None)
    if flow_def is None:
        _owner._fail(
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="flow definition in owner plan",
            actual=fid,
            resume_ref=owner["plan_ref"]["path"],
        )
    return owner, owner_plan, flow_def


def _make_binding_plan_readers(_owner, observations, all_plan_refs, owners_map, entity_id):
    plan_cache: dict[str, dict[str, Any]] = {}
    plan_indexes: dict[str, dict[str, Any]] = {}

    def _load_plan(pref: dict[str, Any]) -> dict[str, Any]:
        pkey = _owner.codec.canonical_digest(pref)
        if pkey not in plan_cache:
            pdoc = _owner.resolver._load_formal_json(observations, pref)
            if pdoc.get("plan_id") != pref["entity_id"] or pdoc.get("revision") != pref["revision"]:
                _owner._fail(
                    _owner.codec.ReasonCode.REVISION_MISMATCH,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=pref["entity_id"],
                    expected=[pref["entity_id"], pref["revision"]],
                    actual=[pdoc.get("plan_id"), pdoc.get("revision")],
                    resume_ref=pref["path"],
                )
            plan_cache[pkey] = pdoc
            all_plan_refs.setdefault(pref["entity_id"], _owner.deepcopy(pref))
        return plan_cache[pkey]

    def _plan_index(pref: dict[str, Any], pdoc: dict[str, Any]) -> dict[str, Any]:
        pkey = _owner.codec.canonical_digest(pref)
        if pkey not in plan_indexes:
            route_memberships_by_req: dict[str, list[str]] = {}
            for row in pdoc["requirement_route_memberships"]:
                route_memberships_by_req.setdefault(row["requirement_id"], []).append(row["flow_id"])
            plan_indexes[pkey] = {
                "req_defs": {r["requirement_id"]: r for r in pdoc["requirements"]},
                "verif_map": {r["requirement_id"]: r for r in pdoc["requirement_verification"]},
                "evidence_refs": {(r["owner"], r["ref"]): r for r in pdoc["evidence_source_refs"]},
                "route_memberships_by_req": route_memberships_by_req,
                "req_evidence_by_id": {r["evidence_id"]: r for r in pdoc["requirement_evidence"]},
            }
        return plan_indexes[pkey]

    def _validate_flow_owner(fid: str, *, resume_ref: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        return _resolve_active_flow_owner(_owner, fid, resume_ref, owners_map, entity_id, _load_plan)
    return _load_plan, _plan_index, _validate_flow_owner
