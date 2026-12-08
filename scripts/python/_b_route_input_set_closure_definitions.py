"""Input set closure definitions."""

from __future__ import annotations

from typing import Any


def _queue_binding_definition_uses(
    _owner,
    applicable_flow_ids,
    direct_plan_refs,
    task_binding_entries,
    owners_map,
    applicable_req_ids,
    entity_id,
    _validate_flow_owner,
    _load_plan,
    _collect_uses,
):
    pending_uses: list[dict[str, Any]] = []
    resolved_def_map: dict[tuple[str, str], dict[str, Any]] = {}

    for flow_id in sorted(applicable_flow_ids):
        owner, _owner_plan, flow_def = _validate_flow_owner(flow_id, resume_ref=_owner.resolver.CATALOG_PATH)
        resolved_def_map[("flow", flow_id)] = owner
        pending_uses.extend(_collect_uses(flow_def))

    for pref in direct_plan_refs:
        plan_doc = _load_plan(pref)
        for kind, plural in (("command", "commands"), ("state", "states")):
            for defn in plan_doc["definitions"][plural]:
                if set(defn.get("requirement_ids", [])) & applicable_req_ids:
                    key = (kind, defn["id"])
                    owner = owners_map.get(key)
                    if owner is None:
                        _owner._fail(
                            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                            stage=_owner.codec.Stage.BUNDLE,
                            entity_id=entity_id,
                            expected="explicit catalog definition owner",
                            actual=list(key),
                            resume_ref=_owner.resolver.CATALOG_PATH,
                        )
                    resolved_def_map[key] = owner
                    pending_uses.extend(_collect_uses(defn))

    for entry in task_binding_entries:
        pending_uses.extend(_collect_uses(entry))
    return pending_uses, resolved_def_map


def _walk_binding_definition_uses(
    _owner,
    pending_uses,
    owners_map,
    entity_id,
    resolved_def_map,
    _load_plan,
    applicable_flow_ids,
    _collect_uses,
):
    visited_defs: set[tuple[str, str, str]] = set()
    while pending_uses:
        use = pending_uses.pop()
        key = (use["kind"], use["definition_id"])
        if key not in owners_map:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="explicit catalog definition owner",
                actual=list(key),
                resume_ref=_owner.resolver.CATALOG_PATH,
            )
        owner = owners_map[key]
        pref = owner["plan_ref"]
        if pref["entity_id"] != use["owner_plan_id"] or pref["revision"] != use["owner_revision"]:
            _owner._fail(
                _owner.codec.ReasonCode.REVISION_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected=[use["owner_plan_id"], use["owner_revision"]],
                actual=[pref["entity_id"], pref["revision"]],
                resume_ref=_owner.resolver.CATALOG_PATH,
            )
        resolved_def_map[key] = owner
        visit_id = (key[0], key[1], _owner.codec.canonical_digest(pref))
        if visit_id in visited_defs:
            continue
        visited_defs.add(visit_id)
        owner_plan = _load_plan(pref)
        plural = {"flow": "flows", "command": "commands", "state": "states"}[key[0]]
        defn = next((r for r in owner_plan["definitions"][plural] if r["id"] == key[1]), None)
        if defn is None:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="declared owner definition in owner plan",
                actual=list(key),
                resume_ref=pref["path"],
            )
        if key[0] == "flow":
            applicable_flow_ids.add(key[1])
        pending_uses.extend(_collect_uses(defn))
