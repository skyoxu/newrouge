"""Stage5 obligations build validate impact and refs."""

from __future__ import annotations

from _b_route_stage5_obligations_binding_build_state import BindingBuildState
import _b_route_stage5_obligations_conserved_tasks as _conserved_tasks
import _b_route_stage5_obligations_impact_evidence as _impact_evidence
import _b_route_stage5_obligations_other_verification_evidence as _other_verification_evidence
import _b_route_stage5_obligations_required_obligations as _required_obligations


def _validate_stage5_impact_and_refs(_owner, state: BindingBuildState):
    (
        state.is_flow_plan, state.plan_disp_flows, state.plan_flow_reqs, state.plan_mapped_flows,
        state.plan_route_flows, state.reverse_impact_known, state.touched_chains, state.touched_paths,
        state.unknown_reason,
    ) = _impact_evidence._prepare_impact(_owner,
        state.conserved_task_ids, state.impact, state.plan, state.plan_verif_by_req,
        state.prior_binding, state.root, state.triplet, state.virtual_files,
    )

    (
        state.expanded_required_flows, state.expanded_required_tests, state.hit_flows,
        state.hit_manifest_paths, state.impact_mode,
    ) = _impact_evidence._derive_flow_impact(_owner,
        state.all_manifests, state.impact, state.is_flow_plan, state.plan_id,
        state.reverse_impact_known, state.touched_chains, state.touched_paths, state.unknown_reason,
    )

    state.future_specs = _impact_evidence._validate_future_obligations(_owner,
        state.bound_required_flow_ids, state.expanded_required_flows, state.hit_flows, state.impact,
    )

    (
        state.catalog_flow_ids, state.conserved_set, state.covered_flows_in_obls,
        state.covered_reqs_in_obls, state.covered_tests_in_obls, state.obls_by_tid,
        state.req_obligations, state.seen_obl_ids, state.tests_by_flow_in_obls,
    ) = _required_obligations._validate_required_obligations(_owner,
        state.bound_required_flow_ids, state.catalog, state.conserved_task_ids,
        state.expanded_required_flows, state.hit_flows, state.plan_id, state.plan_reqs_by_id,
        state.plan_verif_by_req, state.request, state.root, state.snapshot, state.virtual_files,
    )

    state.other_verif_refs, state.other_verif_seen = _other_verification_evidence._verify_other_evidence(_owner,
        state.plan_id, state.req_obligations, state.request, state.root, state.snapshot,
        state.virtual_files,
    )

    _conserved_tasks._require_current_task_coverage(_owner, state.conserved_task_ids, state.origins_by_tid)
