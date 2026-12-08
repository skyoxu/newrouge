"""Input set governed input scopes."""

from __future__ import annotations

import _b_route_input_set_b_route_catalog as _b_route_catalog
import _b_route_input_set_b_route_plan_inputs as _b_route_plan_inputs
import _b_route_input_set_binding_owned_inputs as _binding_owned_inputs
import _b_route_input_set_manifest_observations as _manifest_observations
import _b_route_input_set_peer_task_projections as _peer_task_projections


def _observe_scoped_resource_ids(
    _owner,
    scope_ids_set,
    effective_resolved_definitions,
    task_id,
    transitive_deps,
    flow_peer_task_ids,
    all_plan_refs,
    applicable_reqs_from_bindings,
    applicable_flows_from_bindings,
):
    command_ids = sorted(
        r["definition_id"] for r in effective_resolved_definitions if r["kind"] == "command"
    )
    state_ids = sorted(
        r["definition_id"] for r in effective_resolved_definitions if r["kind"] == "state"
    )
    scope_ids_set.update(
        _owner.op_scope.resource_scopes(
            task_ids=sorted({task_id, *transitive_deps, *flow_peer_task_ids}),
            plan_ids=sorted(all_plan_refs),
            requirement_ids=sorted(applicable_reqs_from_bindings),
            flow_ids=sorted(applicable_flows_from_bindings),
            command_ids=command_ids,
            state_ids=state_ids,
        )
    )


def _observe_governed_b_inputs(
    _owner,
    root_path,
    observations,
    task_id,
    entity_id,
    origin,
    candidate_binding,
    candidate_overlay,
    result,
    master_tasks,
    back_by_tid,
    gameplay_by_tid,
    task_join,
    transitive_deps,
    items,
    sealed_log_paths,
    scope_ids_set,
    extra_adr_refs,
    extra_overlay_refs,
    extra_contract_refs,
):
    catalog, origins, origins_raw = _b_route_catalog._read_governed_input_catalog(_owner, observations, items, extra_adr_refs)
    committed_plan_refs_by_id, all_plan_refs, effective_bindings = _b_route_catalog._read_committed_applicable_bindings(_owner,
        origin, observations, task_id, entity_id,
    )
    (uses_cand, cand_doc_active, cand_ref_active, effective_resolved_definitions,
     effective_dispositions, effective_flow_closure, effective_requirements, owning_scope_ids) = _b_route_catalog._select_effective_task_bindings(_owner,
        candidate_binding, candidate_overlay, origin, observations, task_id, task_join, catalog,
        committed_plan_refs_by_id, all_plan_refs, effective_bindings, result,
    )
    # Build transitive receipt seal index for clean-clone logs/ verification.
    sealed_digests = _owner._build_receipt_seal_index(
        observations, catalog, sorted(owning_scope_ids)
    )
    loaded_plans = _b_route_plan_inputs._observe_input_plan_records(_owner,
        all_plan_refs, observations, items, sealed_digests, sealed_log_paths, entity_id,
    )
    _b_route_plan_inputs._observe_origin_source_refs(_owner, origin, observations, sealed_digests, items, sealed_log_paths, entity_id)
    _b_route_plan_inputs._record_input_origin_and_definition_items(_owner,
        origins, origins_raw, task_id, entity_id, uses_cand, cand_doc_active, cand_ref_active,
        effective_bindings, items, origin, effective_resolved_definitions,
    )
    (manifest_refs_collected, other_verif_refs_collected, applicable_flows_from_bindings,
     applicable_reqs_from_bindings, binding_flows_by_plan, flow_peer_task_ids) = _binding_owned_inputs._observe_binding_and_disposition_inputs(_owner,
        observations, entity_id, task_id, effective_bindings, effective_dispositions, loaded_plans,
        effective_flow_closure, effective_requirements, candidate_overlay, sealed_digests, sealed_log_paths, items,
        extra_adr_refs, extra_overlay_refs, extra_contract_refs,
    )
    _manifest_observations._observe_governed_manifest_and_other_evidence(_owner,
        root_path, task_id, observations, entity_id, master_tasks, candidate_overlay,
        effective_bindings, manifest_refs_collected, other_verif_refs_collected,
        applicable_flows_from_bindings, binding_flows_by_plan, flow_peer_task_ids,
        items, sealed_digests, sealed_log_paths, effective_dispositions, loaded_plans, catalog, extra_contract_refs,
    )
    _peer_task_projections._observe_governed_peer_task_inputs(_owner,
        catalog, task_id, transitive_deps, flow_peer_task_ids, master_tasks, back_by_tid, gameplay_by_tid,
        observations, items, entity_id, extra_adr_refs, extra_overlay_refs, extra_contract_refs,
        cand_doc_active, candidate_overlay, sealed_digests, sealed_log_paths,
    )
    _observe_scoped_resource_ids(_owner,
        scope_ids_set, effective_resolved_definitions, task_id, transitive_deps, flow_peer_task_ids,
        all_plan_refs, applicable_reqs_from_bindings, applicable_flows_from_bindings,
    )
    return owning_scope_ids
