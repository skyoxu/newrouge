"""Stage5 obligations build prepare formal binding."""

from __future__ import annotations

from _b_route_stage5_obligations_binding_build_state import BindingBuildState
import _b_route_stage5_obligations_binding_allocation as _binding_allocation
import _b_route_stage5_obligations_binding_input_sets as _binding_input_sets
import _b_route_stage5_obligations_binding_mappings as _binding_mappings
import _b_route_stage5_obligations_binding_targets as _binding_targets
import _b_route_stage5_obligations_obligation_retirements as _obligation_retirements
import _b_route_stage5_obligations_task_reverification as _task_reverification


def _prepare_stage5_formal_binding(_owner, state: BindingBuildState):
    _obligation_retirements._verify_semantic_counts(_owner, state.covered_tests_in_obls, state.plan, state.plan_id, state.request)

    state.prior_obls_by_tid = _task_reverification._derive_task_reverification(_owner,
        state._has_retirement, state.conserved_task_ids, state.obls_by_tid, state.plan_verif_by_req,
        state.prior_binding, state.prior_obls_by_id,
    )

    state.obl_reverify_info = _task_reverification._derive_obligation_reverification(_owner,
        state._effective_obl_flows, state.bound_manifest_tests, state.prior_obls_by_id,
        state.prior_obls_by_tid, state.req_obligations, state.triplet,
    )

    state.formal_obligations = _binding_mappings._build_formal_obligations(_owner,
        state.bound_manifest_flows, state.catalog_flow_ids, state.obl_reverify_info,
        state.plan_flow_to_manifest_flow, state.plan_id, state.plan_req_set, state.prior_obls_by_id,
        state.public_retirements, state.req_obligations, state.requires_mvg_manifest,
        state.synthetic_future_formal_obls,
    )

    (
        state.new_task_mappings, state.unique_manifest_refs, state.unique_other_refs,
    ) = _binding_mappings._build_mappings_and_refs(_owner,
        state.bound_manifest_refs, state.obls_by_tid, state.other_verif_refs, state.prior_binding,
    )

    (
        state.binding_path, state.binding_revision, state.stage5_binding, state.stage5_binding_raw,
    ) = _binding_allocation._allocate_binding(_owner,
        state.allocations, state.formal_obligations, state.inventory_ops, state.new_task_mappings,
        state.operation_id, state.plan, state.plan_id, state.prior_binding, state.root,
        state.unique_manifest_refs, state.unique_other_refs,
    )

    state.task_input_set_digests = _binding_input_sets._verify_candidate_input_sets(_owner,
        state.binding_path, state.conserved_task_ids, state.pre_sync_overrides,
        state.read_operation_id, state.root, state.stage5_binding_raw, state.virtual_files,
    )

    state.targets, state.updated_origins = _binding_targets._stage_binding_targets(_owner,
        state.binding_path, state.conserved_set, state.origins, state.origins_raw, state.plan_id,
        state.stage5_binding, state.stage5_binding_raw,
    )
