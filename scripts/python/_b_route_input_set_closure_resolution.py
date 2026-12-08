"""Input set closure resolution."""

from __future__ import annotations

from typing import Any
import _b_route_input_set_closure_definitions as _closure_definitions
import _b_route_input_set_closure_plan_index as _closure_plan_index
import _b_route_input_set_closure_requirements as _closure_requirements


def _recompute_task_closure_for_effective_bindings(
    _owner,
    *,
    observations: preflight.Observations,
    catalog: dict[str, Any],
    task_id: int,
    effective_bindings: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any], bool]],
    all_plan_refs: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str], list[str], set[str]]:
    """Recompute task-scoped resolved_definitions, dispositions, flows, reqs, and owning scopes."""
    entity_id = str(task_id)
    owners_map: dict[tuple[str, str], dict[str, Any]] = {}
    for row in catalog["definition_owners"]:
        owners_map[(row["kind"], row["definition_id"])] = _owner.deepcopy(row)

    _load_plan, _plan_index, _validate_flow_owner = _closure_plan_index._make_binding_plan_readers(_owner,
        observations, all_plan_refs, owners_map, entity_id,
    )

    dispositions: list[dict[str, Any]] = []
    seen_dispositions: set[tuple[str, int, str]] = set()
    applicable_flow_ids: set[str] = set()
    applicable_req_ids: set[str] = set()
    task_binding_entries: list[Any] = []

    def _validate_req(target_plan_ref: dict[str, Any], target_plan_doc: dict[str, Any], req_id: str) -> None:
        _closure_requirements._observe_requirement_disposition(_owner,
            target_plan_ref, target_plan_doc, req_id, _plan_index, applicable_req_ids, entity_id,
            _validate_flow_owner, applicable_flow_ids, seen_dispositions, dispositions,
        )
    direct_plan_refs = _closure_requirements._observe_binding_requirements(_owner,
        effective_bindings, _load_plan, task_binding_entries, task_id, entity_id, _validate_flow_owner, applicable_flow_ids, _validate_req,
    )

    use_fields = {"kind", "definition_id", "owner_plan_id", "owner_revision"}

    def _collect_uses(obj: Any) -> list[dict[str, Any]]:
        return [child for child in _owner.records._walk(obj) if type(child) is dict and set(child) == use_fields]

    pending_uses, resolved_def_map = _closure_definitions._queue_binding_definition_uses(_owner,
        applicable_flow_ids, direct_plan_refs, task_binding_entries, owners_map, applicable_req_ids,
        entity_id, _validate_flow_owner, _load_plan, _collect_uses,
    )
    _closure_definitions._walk_binding_definition_uses(_owner,
        pending_uses, owners_map, entity_id, resolved_def_map, _load_plan, applicable_flow_ids, _collect_uses,
    )

    sorted_resolved_defs = sorted(resolved_def_map.values(), key=_owner.resolver._def_owner_sort_key)
    sorted_dispositions = sorted(dispositions, key=_owner.resolver._disposition_sort_key)
    applicable_flow_closure = sorted(
        applicable_flow_ids | {k[1] for k in resolved_def_map if k[0] == "flow"}
    )
    applicable_plan_keys = {_owner.codec.canonical_digest(pref) for pref in all_plan_refs.values()}
    owning_scope_ids: set[str] = set()
    for head in catalog["scope_heads"]:
        head_plan_keys = {_owner.codec.canonical_digest(ref) for ref in head["plan_refs"]}
        if head_plan_keys & applicable_plan_keys:
            owning_scope_ids.add(head["scope_id"])
    return (
        sorted_resolved_defs,
        sorted_dispositions,
        applicable_flow_closure,
        sorted(applicable_req_ids),
        owning_scope_ids,
    )
