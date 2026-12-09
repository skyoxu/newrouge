"""Task resolver applicable definition closure."""

from __future__ import annotations

from _b_route_task_resolver_applicable_state import ApplicableTaskClosure
from typing import Any
import _b_route_task_resolver_applicable_membership as _applicable_membership


def _collect_applicable_uses(_owner, obj: Any):
    use_fields = {"kind", "definition_id", "owner_plan_id", "owner_revision"}
    return [child for child in _owner.records._walk(obj) if type(child) is dict and set(child) == use_fields]


def _seed_applicable_definition_closure(_owner, state: ApplicableTaskClosure):
    state.pending_uses: list[dict[str, Any]] = []
    state.resolved_def_map: dict[tuple[str, str], dict[str, Any]] = {}

    # Seed (a): task-applicable flows.
    for flow_id in sorted(state.applicable_flow_ids):
        owner, _owner_plan, flow_def = _applicable_membership._validate_applicable_flow_owner(_owner, state, flow_id, resume_ref=_owner.CATALOG_PATH)
        state.resolved_def_map[("flow", flow_id)] = owner
        state.pending_uses.extend(_collect_applicable_uses(_owner, flow_def))

    # Seed (b): commands and states in applicable plans whose requirement_ids intersect applicable_req_ids.
    for pref in state.sorted_plan_refs:
        plan_doc = _applicable_membership._load_applicable_plan(_owner, state, pref)
        for kind, plural in (("command", "commands"), ("state", "states")):
            for defn in plan_doc["definitions"][plural]:
                if set(defn.get("requirement_ids", [])) & state.applicable_req_ids:
                    key = (kind, defn["id"])
                    owner = state.owners_map.get(key)
                    if owner is None:
                        _owner._fail(
                            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                            stage=_owner.codec.Stage.BUNDLE,
                            entity_id=str(state.task_id),
                            expected="explicit catalog definition owner",
                            actual=list(key),
                            resume_ref=_owner.CATALOG_PATH,
                        )
                    state.resolved_def_map[key] = owner
                    state.pending_uses.extend(_collect_applicable_uses(_owner, defn))

    # Seed (c): logical definition uses inside the task's active binding entries.
    for entry in state.task_binding_entries:
        state.pending_uses.extend(_collect_applicable_uses(_owner, entry))


def _resolve_applicable_definition_closure(_owner, state: ApplicableTaskClosure):
    visited_defs: set[tuple[str, str, str]] = set()
    while state.pending_uses:
        use = state.pending_uses.pop()
        key = (use["kind"], use["definition_id"])
        if key not in state.owners_map:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="explicit catalog definition owner",
                actual=list(key),
                resume_ref=_owner.CATALOG_PATH,
            )
        owner = state.owners_map[key]
        pref = owner["plan_ref"]
        if pref["entity_id"] != use["owner_plan_id"] or pref["revision"] != use["owner_revision"]:
            _owner._fail(
                _owner.codec.ReasonCode.REVISION_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected=[use["owner_plan_id"], use["owner_revision"]],
                actual=[pref["entity_id"], pref["revision"]],
                resume_ref=_owner.CATALOG_PATH,
            )
        state.resolved_def_map[key] = owner
        visit_id = (key[0], key[1], _owner.codec.canonical_digest(pref))
        if visit_id in visited_defs:
            continue
        visited_defs.add(visit_id)
        owner_plan = _applicable_membership._load_applicable_plan(_owner, state, pref)
        plural = {"flow": "flows", "command": "commands", "state": "states"}[key[0]]
        defn = next((r for r in owner_plan["definitions"][plural] if r["id"] == key[1]), None)
        if defn is None:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="declared owner definition in owner plan",
                actual=list(key),
                resume_ref=pref["path"],
            )
        if key[0] == "flow":
            state.applicable_flow_ids.add(key[1])
        state.pending_uses.extend(_collect_applicable_uses(_owner, defn))

    state.sorted_resolved_definitions = sorted(state.resolved_def_map.values(), key=_owner._def_owner_sort_key)
    state.sorted_dispositions = sorted(state.dispositions, key=_owner._disposition_sort_key)
    state.applicable_flow_closure = sorted(
        state.applicable_flow_ids | {k[1] for k in state.resolved_def_map if k[0] == "flow"}
    )
    state.applicable_command_ids = sorted(k[1] for k in state.resolved_def_map if k[0] == "command")
    state.applicable_state_ids = sorted(k[1] for k in state.resolved_def_map if k[0] == "state")
    state.applicable_plan_ids = sorted({ref["entity_id"] for ref in state.sorted_plan_refs} | {
        row["plan_ref"]["entity_id"] for row in state.sorted_resolved_definitions
    })
