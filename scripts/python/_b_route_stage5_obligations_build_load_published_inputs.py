"""Stage5 obligations build load published inputs."""

from __future__ import annotations

from _b_route_stage5_obligations_binding_build_state import BindingBuildState
import _b_route_stage5_obligations_bound_manifest_evidence as _bound_manifest_evidence
import _b_route_stage5_obligations_conserved_tasks as _conserved_tasks
import _b_route_stage5_obligations_manifest_coverage_index as _manifest_coverage_index
import _b_route_stage5_obligations_manifest_delta_review as _manifest_delta_review
import _b_route_stage5_obligations_plan_requirements as _plan_requirements
import _b_route_stage5_obligations_published_binding as _published_binding
import _b_route_stage5_obligations_repository_manifests as _repository_manifests


def _load_stage5_published_inputs(_owner, state: BindingBuildState):
    (
        state.catalog, state.catalog_raw, state.origins, state.origins_raw, state.plan,
        state.plan_ref, state.prior_binding, state.prior_binding_ref, state.triplet,
    ) = _published_binding._load_published_binding(_owner,
        state.plan_id, state.pre_sync_overrides, state.root, state.scope_id, state.snapshot,
    )

    state.conserved_task_ids, state.origins_by_tid = _conserved_tasks._conserve_stage4_tasks(_owner,
        state.plan_id, state.pre_sync_overrides, state.prior_binding, state.prior_binding_ref,
        state.read_operation_id, state.root,
    )

    (
        state.mapped_req_ids, state.plan_app_by_req, state.plan_ev_refs, state.plan_reqs_by_id,
        state.plan_verif_by_req,
    ) = _plan_requirements._collect_requirement_mappings(_owner,
        state.plan, state.plan_id, state.plan_ref, state.prior_binding,
    )

    (
        state.public_sync_path_set, state.sync_entries, state.virtual_files,
    ) = _manifest_delta_review._review_manifest_deltas(_owner,
        state.request, state.root, state.saved_public_sync, state.snapshot, state.triplet,
    )

    (
        state.bound_manifest_refs, state.bound_manifests, state.cumulative_manifests, state.impact,
    ) = _bound_manifest_evidence._load_bound_manifest_evidence(_owner,
        state.plan_id, state.request, state.root, state.snapshot, state.triplet, state.virtual_files,
    )

    state.all_manifests, state.bound_manifest_docs = _repository_manifests._collect_repo_manifests(_owner,
        state.bound_manifests, state.cumulative_manifests, state.root, state.snapshot, state.triplet,
        state.virtual_files,
    )

    (
        state.bound_manifest_flows, state.bound_manifest_tests, state.bound_required_flow_ids,
    ) = _manifest_coverage_index._index_manifest_coverage(_owner,
        state.all_manifests, state.bound_manifest_docs,
    )
