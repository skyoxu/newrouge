"""Stage5 obligations build validate coverage and retirements."""

from __future__ import annotations

from _b_route_stage5_obligations_binding_build_state import BindingBuildState
import _b_route_stage5_obligations_conserve_prior_obligations as _conserve_prior_obligations
import _b_route_stage5_obligations_flow_coverage as _flow_coverage
import _b_route_stage5_obligations_manifest_handoff_roles as _manifest_handoff_roles
import _b_route_stage5_obligations_nonflow_coverage as _nonflow_coverage
import _b_route_stage5_obligations_obligation_retirements as _obligation_retirements
import _b_route_stage5_obligations_role_prerequisites as _role_prerequisites


def _validate_stage5_coverage_and_retirements(_owner, state: BindingBuildState):
    (
        state.plan_flow_to_manifest_flow, state.required_flows, state.requires_mvg_manifest,
    ) = _flow_coverage._verify_required_flow_coverage(_owner,
        state.bound_manifest_flows, state.bound_manifest_tests, state.bound_manifests,
        state.covered_flows_in_obls, state.covered_reqs_in_obls, state.covered_tests_in_obls,
        state.expanded_required_flows, state.expanded_required_tests, state.hit_flows,
        state.hit_manifest_paths, state.impact_mode, state.is_flow_plan, state.plan,
        state.plan_disp_flows, state.plan_flow_reqs, state.plan_id, state.plan_mapped_flows,
        state.plan_route_flows, state.req_obligations, state.scope_id, state.tests_by_flow_in_obls,
    )

    state.all_plan_and_mapped_rids = _nonflow_coverage._verify_nonflow_coverage(_owner,
        state.covered_reqs_in_obls, state.mapped_req_ids, state.other_verif_refs, state.plan,
        state.plan_app_by_req, state.plan_ev_refs, state.plan_id, state.plan_ref,
        state.plan_reqs_by_id, state.plan_verif_by_req, state.req_obligations,
        state.requires_mvg_manifest,
    )

    state.dependency_summary = _role_prerequisites._verify_role_prerequisites(_owner,
        state.conserved_task_ids, state.plan_id, state.request, state.triplet,
    )

    _manifest_handoff_roles._verify_cross_plan_flow_roles(_owner,
        state.bound_manifest_docs, state.covered_flows_in_obls, state.prior_binding,
        state.prior_binding_ref, state.required_flows, state.snapshot,
    )

    (
        state._effective_obl_flows, state._has_retirement, state.plan_req_set,
        state.synthetic_future_by_id, state.synthetic_future_formal_obls, state.validated_retirements,
    ) = _obligation_retirements._prepare_retirements(_owner,
        state.future_specs, state.plan_id, state.plan_reqs_by_id, state.req_obligations,
        state.request, state.root, state.seen_obl_ids, state.snapshot,
    )

    state.prior_obls_by_id = _conserve_prior_obligations._verify_prior_obligation_conservation(_owner,
        state._effective_obl_flows, state._has_retirement, state.bound_manifest_tests, state.plan,
        state.prior_binding, state.req_obligations, state.synthetic_future_by_id,
    )

    _obligation_retirements._verify_prior_evidence_conservation(_owner,
        state._has_retirement, state.all_plan_and_mapped_rids, state.bound_manifests,
        state.other_verif_refs, state.plan_verif_by_req, state.prior_binding,
    )

    state.public_retirements = _obligation_retirements._record_retirements(_owner,
        state.other_verif_refs, state.other_verif_seen, state.validated_retirements,
    )
