"""Input set binding owned inputs."""

from __future__ import annotations

from typing import Any
import _b_route_input_set_binding_item_projections as _binding_item_projections
import _b_route_input_set_binding_owned_evidence as _binding_owned_evidence
import _b_route_input_set_requirement_evidence as _requirement_evidence


def _observe_effective_binding_items(
    _owner,
    effective_bindings,
    observations,
    entity_id,
    task_id,
    loaded_plans,
    candidate_overlay,
    sealed_digests,
    sealed_log_paths,
    items,
    extra_adr_refs,
    extra_overlay_refs,
    extra_contract_refs,
    binding_flows_by_plan,
    applicable_flows_from_bindings,
    applicable_reqs_from_bindings,
    applicable_reqs_by_plan,
    manifest_refs_collected,
    other_verif_refs_collected,
):
    for pid in sorted(effective_bindings):
        bref, braw, bdoc, mapping, is_committed = effective_bindings[pid]
        b_stage = bdoc["stage"]
        b_return_stage = b_stage if b_stage in ("3C", "4", "5") else "4"
        _binding_item_projections._record_binding_mapping_projection(_owner,
            pid, bdoc, bref, braw, b_stage, b_return_stage, is_committed, items,
        )
        binding_flows_by_plan.setdefault(pid, set()).update(mapping["flow_ids"])
        applicable_flows_from_bindings.update(mapping["flow_ids"])
        applicable_reqs_from_bindings.update(mapping["requirement_ids"])
        applicable_reqs_by_plan.setdefault(pid, set()).update(mapping["requirement_ids"])
        _binding_item_projections._record_binding_stage4_projections(_owner, pid, bdoc, b_stage, loaded_plans, items, is_committed)
        _binding_owned_evidence._observe_binding_object_refs(_owner,
            task_id, bdoc, extra_contract_refs, extra_overlay_refs, extra_adr_refs, observations,
            sealed_digests, is_committed, items, sealed_log_paths, entity_id, candidate_overlay,
        )
        _binding_owned_evidence._observe_binding_obligation_refs(_owner,
            pid, bdoc, mapping, binding_flows_by_plan, applicable_flows_from_bindings,
            applicable_reqs_from_bindings, applicable_reqs_by_plan, manifest_refs_collected,
            other_verif_refs_collected, is_committed, extra_contract_refs, extra_overlay_refs, extra_adr_refs,
            observations, sealed_digests, items, sealed_log_paths, entity_id, candidate_overlay,
        )


def _observe_binding_and_disposition_inputs(
    _owner,
    observations,
    entity_id,
    task_id,
    effective_bindings,
    effective_dispositions,
    loaded_plans,
    effective_flow_closure,
    effective_requirements,
    candidate_overlay,
    sealed_digests,
    sealed_log_paths,
    items,
    extra_adr_refs,
    extra_overlay_refs,
    extra_contract_refs,
):
    manifest_refs_collected: list[tuple[str, dict[str, Any], bool]] = []
    other_verif_refs_collected: list[tuple[dict[str, Any], bool]] = []
    applicable_flows_from_bindings: set[str] = set(effective_flow_closure)
    applicable_reqs_from_bindings: set[str] = set(effective_requirements)
    applicable_reqs_by_plan: dict[str, set[str]] = {}
    binding_flows_by_plan: dict[str, set[str]] = {}
    flow_peer_task_ids: set[int] = set()

    for disp in effective_dispositions:
        dpid = disp["plan_id"]
        applicable_reqs_by_plan.setdefault(dpid, set()).add(disp["requirement_id"])
        if disp["disposition"] == "flow" and disp.get("flow_id"):
            binding_flows_by_plan.setdefault(dpid, set()).add(disp["flow_id"])
        for rfid in disp.get("route_flow_ids", []):
            binding_flows_by_plan.setdefault(dpid, set()).add(rfid)
    _observe_effective_binding_items(_owner,
        effective_bindings, observations, entity_id, task_id, loaded_plans, candidate_overlay, sealed_digests,
        sealed_log_paths, items, extra_adr_refs, extra_overlay_refs, extra_contract_refs, binding_flows_by_plan,
        applicable_flows_from_bindings, applicable_reqs_from_bindings, applicable_reqs_by_plan,
        manifest_refs_collected, other_verif_refs_collected,
    )
    plan_disp_ev_ids = _requirement_evidence._collect_disposition_evidence_refs(_owner,
        effective_dispositions, loaded_plans, other_verif_refs_collected,
        observations, sealed_digests, items, sealed_log_paths, entity_id,
    )
    _requirement_evidence._observe_requirement_evidence_items(_owner,
        loaded_plans, applicable_reqs_by_plan, other_verif_refs_collected, plan_disp_ev_ids, entity_id,
        applicable_flows_from_bindings, observations, sealed_digests, items, sealed_log_paths,
    )
    return (
        manifest_refs_collected, other_verif_refs_collected, applicable_flows_from_bindings,
        applicable_reqs_from_bindings, binding_flows_by_plan, flow_peer_task_ids,
    )
