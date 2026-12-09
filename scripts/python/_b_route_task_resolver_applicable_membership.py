"""Task resolver applicable membership."""

from __future__ import annotations

from _b_route_task_resolver_applicable_state import ApplicableTaskClosure
from typing import Any


def _verify_applicable_task_membership(_owner, state: ApplicableTaskClosure):
    state.origin_plans = {_owner.codec.canonical_digest(ref): ref for ref in state.origins_row["plan_refs"]}
    state.origin_bindings = {_owner.codec.canonical_digest(ref): ref for ref in state.origins_row["binding_refs"]}
    catalog_plans = {_owner.codec.canonical_digest(ref): ref for ref in state.catalog_row["plan_refs"]}
    catalog_bindings = {_owner.codec.canonical_digest(ref): ref for ref in state.catalog_row["binding_refs"]}
    active_plan_map = {
        _owner.codec.canonical_digest(binding_doc["plan_ref"]): binding_doc["plan_ref"]
        for _, binding_doc, _ in state.active_bindings
    }
    active_binding_map = {
        _owner.codec.canonical_digest(binding_ref): binding_ref
        for binding_ref, _, _ in state.active_bindings
    }

    if state.origin_plans != catalog_plans or state.origin_plans != active_plan_map:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="identical plan_refs across origins.tasks, catalog.task_index, and active bindings",
            actual={
                "origins_plans": sorted(state.origin_plans),
                "catalog_plans": sorted(catalog_plans),
                "active_binding_plans": sorted(active_plan_map),
            },
            resume_ref=_owner.ORIGINS_PATH,
        )
    if state.origin_bindings != catalog_bindings or state.origin_bindings != active_binding_map:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="identical binding_refs across origins.tasks, catalog.task_index, and active bindings",
            actual={
                "origins_bindings": sorted(state.origin_bindings),
                "catalog_bindings": sorted(catalog_bindings),
                "active_bindings": sorted(active_binding_map),
            },
            resume_ref=_owner.ORIGINS_PATH,
        )
    if not state.origin_plans or not state.origin_bindings:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="nonempty applicable plan_refs and binding_refs for B-route Task",
            actual={"plan_count": len(state.origin_plans), "binding_count": len(state.origin_bindings)},
            resume_ref=_owner.ORIGINS_PATH,
        )

    state.sorted_plan_refs = sorted((_owner.deepcopy(r) for r in state.origin_plans.values()), key=_owner._plan_ref_sort_key)
    state.sorted_binding_refs = sorted((_owner.deepcopy(r) for r in state.origin_bindings.values()), key=_owner._plan_ref_sort_key)
    state.sorted_source_refs = sorted((_owner.deepcopy(r) for r in state.origins_row["source_refs"]), key=_owner._owned_ref_sort_key)
    for sref in state.sorted_source_refs:
        _owner._observe_non_log_owned_ref(sref, state.observations)


def _index_applicable_plan_owners(_owner, state: ApplicableTaskClosure):
    state.owners_map: dict[tuple[str, str], dict[str, Any]] = {}
    for row in state.catalog["definition_owners"]:
        owner_key = (row["kind"], row["definition_id"])
        if owner_key in state.owners_map:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="unique (kind, definition_id) in catalog.definition_owners",
                actual=list(owner_key),
                resume_ref=_owner.CATALOG_PATH,
            )
        state.owners_map[owner_key] = _owner.deepcopy(row)
    state.loaded_plans: dict[str, dict[str, Any]] = {}
    for pref in state.sorted_plan_refs:
        _load_applicable_plan(_owner, state, pref)


def _load_applicable_plan(_owner, state: ApplicableTaskClosure, pref: dict[str, Any]):
    key = _owner.codec.canonical_digest(pref)
    if key not in state.loaded_plans:
        plan_doc = _owner._load_formal_json(state.observations, pref)
        if plan_doc.get("plan_id") != pref["entity_id"] or plan_doc.get("revision") != pref["revision"]:
            _owner._fail(
                _owner.codec.ReasonCode.REVISION_MISMATCH,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=pref["entity_id"],
                expected=[pref["entity_id"], pref["revision"]],
                actual=[plan_doc.get("plan_id"), plan_doc.get("revision")],
                resume_ref=pref["path"],
            )
        state.loaded_plans[key] = plan_doc
    return state.loaded_plans[key]


def _applicable_plan_index(_owner, state: ApplicableTaskClosure, pref: dict[str, Any], pdoc: dict[str, Any]):
    pkey = _owner.codec.canonical_digest(pref)
    if pkey not in state.plan_indexes:
        req_evidence_by_id: dict[str, dict[str, Any]] = {}
        for row in pdoc["requirement_evidence"]:
            ev_id = row["evidence_id"]
            if ev_id in req_evidence_by_id:
                _owner._fail(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=str(state.task_id),
                    expected="unique evidence_id in plan.requirement_evidence",
                    actual=ev_id,
                    resume_ref=pref["path"],
                )
            req_evidence_by_id[ev_id] = row
        route_memberships_by_req: dict[str, list[str]] = {}
        for row in pdoc["requirement_route_memberships"]:
            route_memberships_by_req.setdefault(row["requirement_id"], []).append(row["flow_id"])
        state.plan_indexes[pkey] = {
            "req_defs": {r["requirement_id"]: r for r in pdoc["requirements"]},
            "verif_map": {r["requirement_id"]: r for r in pdoc["requirement_verification"]},
            "evidence_refs": {(r["owner"], r["ref"]): r for r in pdoc["evidence_source_refs"]},
            "route_memberships_by_req": route_memberships_by_req,
            "req_evidence_by_id": req_evidence_by_id,
        }
    return state.plan_indexes[pkey]


def _validate_applicable_flow_owner(_owner, state: ApplicableTaskClosure, fid: str, *, resume_ref: str):
    owner = state.owners_map.get(("flow", fid))
    if owner is None:
        _owner._fail(
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="catalog definition_owner for flow",
            actual=fid,
            resume_ref=resume_ref,
        )
    owner_plan = _load_applicable_plan(_owner, state, owner["plan_ref"])
    flow_def = next((f for f in owner_plan["definitions"]["flows"] if f["id"] == fid), None)
    if flow_def is None:
        _owner._fail(
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="flow definition in owner plan",
            actual=fid,
            resume_ref=owner["plan_ref"]["path"],
        )
    return owner, owner_plan, flow_def
