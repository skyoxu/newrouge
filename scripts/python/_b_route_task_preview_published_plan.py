"""Task preview published plan."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_preview_catalog_bundle(_owner, obs, committed):
    obs.scan("docs/planning/b-route")
    catalog_raw = obs.read(_owner.records.CATALOG_PATH)
    if _owner.codec.raw_digest(catalog_raw) != committed["catalog_raw_digest"]:
        _owner._fail(
            _owner.codec.ReasonCode.FILE_CHANGED,
            owning_stage="3B",
            entity_id=_owner.records.CATALOG_PATH,
            expected=committed["catalog_raw_digest"],
            actual=_owner.codec.raw_digest(catalog_raw),
            resume_ref=_owner.records.CATALOG_PATH,
            path=_owner.records.CATALOG_PATH,
        )
    catalog = _owner.codec.strict_json_loads(catalog_raw)
    policy = obs.json(catalog["policy_ref"]["path"])
    origins = obs.json(catalog["origins_ref"]["path"])
    return catalog, policy, origins


def _load_preview_scope_records(_owner, obs, catalog, catalog_scope_id, scope_id, plan_id, committed):
    scope_head = next(
        (row for row in catalog["scope_heads"] if row["scope_id"] == catalog_scope_id),
        None,
    )
    if scope_head is None:
        _owner._fail(
            _owner.codec.ReasonCode.UNPUBLISHED,
            owning_stage="3B",
            entity_id=scope_id,
            expected="committed scope head in catalog",
            actual=[row["scope_id"] for row in catalog["scope_heads"]],
            resume_ref=_owner.records.CATALOG_PATH,
            path=_owner.records.CATALOG_PATH,
        )

    plan_ref = next(
        (row for row in scope_head["plan_refs"] if row["entity_id"] == plan_id),
        None,
    )
    if plan_ref is None or plan_ref["path"] not in committed["formal_paths"]:
        _owner._fail(
            _owner.codec.ReasonCode.UNPUBLISHED,
            owning_stage="3B",
            entity_id=plan_id,
            expected="plan_id present in committed catalog scope head",
            actual=[row["entity_id"] for row in scope_head["plan_refs"]],
            resume_ref=_owner.records.CATALOG_PATH,
            path=_owner.records.CATALOG_PATH,
        )

    plan_raw = obs.read(plan_ref["path"])
    plan = _owner.codec.strict_json_loads(plan_raw)
    obs.read(scope_head["receipt_ref"]["path"])

    existing_binding_ref = next(
        (row for row in scope_head["binding_refs"] if row["entity_id"] == plan_id),
        None,
    )
    existing_binding = None
    if existing_binding_ref is not None:
        existing_binding = obs.json(existing_binding_ref["path"])

    for ref in scope_head["plan_refs"]:
        obs.read(ref["path"])
    for ref in scope_head["binding_refs"]:
        obs.read(ref["path"])
    return scope_head, plan_ref, plan, existing_binding_ref, existing_binding


def _load_preview_flow_owners(_owner, obs, plan_ref, plan, catalog):
    loaded_owner_plans: dict[str, dict[str, Any]] = {plan_ref["path"]: plan}
    catalog_flows_by_id: dict[str, dict[str, Any]] = {}
    for owner in catalog.get("definition_owners", []):
        owner_path = owner["plan_ref"]["path"]
        if owner_path not in loaded_owner_plans:
            loaded_owner_plans[owner_path] = obs.json(owner_path)
        else:
            obs.read(owner_path)
        if owner.get("kind") == "flow":
            owner_plan = loaded_owner_plans[owner_path]
            for frow in owner_plan.get("definitions", {}).get("flows", []):
                if frow["id"] == owner["definition_id"]:
                    catalog_flows_by_id[frow["id"]] = frow
                    break
    return catalog_flows_by_id


def _resolve_plan_flows(
    _owner, plan: dict[str, Any], catalog_flows_by_id: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Resolve all Flows owned by this plan plus external shared Flows referenced from catalog."""
    flows: dict[str, dict[str, Any]] = {row["id"]: row for row in plan["definitions"]["flows"]}
    referenced_ids: set[str] = set()
    for ref in plan.get("logical_references", []):
        if isinstance(ref, dict) and ref.get("kind") == "flow" and isinstance(ref.get("definition_id"), str):
            referenced_ids.add(ref["definition_id"])
    for row in plan.get("requirement_verification", []):
        if isinstance(row, dict) and isinstance(row.get("flow_id"), str):
            referenced_ids.add(row["flow_id"])
    for row in plan.get("requirement_route_memberships", []):
        if isinstance(row, dict) and isinstance(row.get("flow_id"), str):
            referenced_ids.add(row["flow_id"])
    for row in plan.get("requirement_evidence", []):
        if isinstance(row, dict):
            for fid in row.get("flow_ids", []):
                if isinstance(fid, str):
                    referenced_ids.add(fid)
    for fid in sorted(referenced_ids):
        if fid not in flows and fid in catalog_flows_by_id:
            flows[fid] = catalog_flows_by_id[fid]
    return flows


def _resolve_catalog_scope_id(_owner, root: Path, *, plan_id: str, scope_id: str) -> str:
    """Resolve human scope_id directly or via Story 2.7 canonical plan:<sha256> scope head."""
    try:
        cat_raw = _owner.codec.read_reference_bytes(root, _owner.records.CATALOG_PATH)
        cat_doc = _owner.codec.strict_json_loads(cat_raw)
    except (_owner.codec.CodecError, OSError):
        return scope_id
    if type(cat_doc) is not dict or type(cat_doc.get("scope_heads")) is not list:
        return scope_id
    heads = cat_doc["scope_heads"]
    if any(isinstance(row, dict) and row.get("scope_id") == scope_id for row in heads):
        return scope_id
    try:
        canonical_plan_scope = _owner.op_scope.resource_scopes(plan_ids=[plan_id])[0]
    except _owner.codec.CodecError:
        return scope_id
    for row in heads:
        if (
            isinstance(row, dict)
            and row.get("scope_id") == canonical_plan_scope
            and any(isinstance(p, dict) and p.get("entity_id") == plan_id for p in row.get("plan_refs") or [])
        ):
            return canonical_plan_scope
    return scope_id


def _load_committed_plan(
    _owner, root: Path, obs: preflight.Observations, *, plan_id: str, scope_id: str,
) -> dict[str, Any]:
    catalog_scope_id = _owner._resolve_catalog_scope_id(root, plan_id=plan_id, scope_id=scope_id)
    try:
        committed = _owner.commit.read_committed(root, scope_ids=[catalog_scope_id])
    except _owner.codec.CodecError as error:
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                error.diagnostic.reason_code,
                error.diagnostic.stage or _owner.codec.Stage.BUNDLE,
                error.diagnostic.entity_id or plan_id,
                _owner._tag_diagnostic(error.diagnostic, owning_stage="3B", entity_id=plan_id, resume_ref=_owner.records.CATALOG_PATH)["expected"],
                _owner._tag_diagnostic(error.diagnostic, owning_stage="3B", entity_id=plan_id, resume_ref=_owner.records.CATALOG_PATH)["actual"],
                error.diagnostic.resume_ref or _owner.records.CATALOG_PATH,
            )
        ) from error

    catalog, policy, origins = _load_preview_catalog_bundle(_owner, obs, committed)
    scope_head, plan_ref, plan, existing_binding_ref, existing_binding = _load_preview_scope_records(_owner,
        obs, catalog, catalog_scope_id, scope_id, plan_id, committed,
    )
    catalog_flows_by_id = _load_preview_flow_owners(_owner, obs, plan_ref, plan, catalog)

    return {
        "committed": committed,
        "catalog": catalog,
        "policy": policy,
        "origins": origins,
        "scope_head": scope_head,
        "plan_ref": plan_ref,
        "plan": plan,
        "existing_binding_ref": existing_binding_ref,
        "existing_binding": existing_binding,
        "catalog_flows_by_id": catalog_flows_by_id,
    }
