"""Stage5 obligations build freeze binding publication."""

from __future__ import annotations

from _b_route_stage5_obligations_binding_build_state import BindingBuildState
import _b_route_stage5_obligations_binding_targets as _binding_targets
import _b_route_stage5_obligations_frozen_envelope as _frozen_envelope


def _freeze_stage5_binding_publication(_owner, state: BindingBuildState):
    (
        state.new_scope_ids, state.old_scope_ids, state.proposed_allocations, state.scope_ids,
    ) = _binding_targets._resolve_binding_scope_ids(_owner,
        state.allocations, state.binding_revision, state.catalog, state.conserved_task_ids,
        state.operation_id, state.plan, state.plan_id, state.public_sync_path_set, state.scope_id,
        state.targets, state.triplet, state.updated_origins,
    )

    state.authority_refs, state.bundle = _frozen_envelope._collect_frozen_authorities(_owner,
        state.catalog, state.catalog_raw, state.pre_sync_overrides, state.public_sync_path_set,
        state.root, state.scope_id, state.scope_ids, state.snapshot, state.stage5_binding,
        state.sync_entries, state.targets, state.triplet, state.updated_origins,
    )

    state.frozen = _frozen_envelope._build_frozen_envelope(_owner,
        state.authority_refs, state.bundle, state.catalog_raw, state.new_scope_ids,
        state.old_scope_ids, state.plan_id, state.plan_ref, state.prior_binding_ref,
        state.proposed_allocations, state.request, state.scope_id, state.scope_ids,
        state.sync_entries, state.targets, state.task_input_set_digests,
    )

    _frozen_envelope._validate_draft_publication(_owner,
        state.catalog, state.catalog_raw, state.frozen, state.operation_id, state.root, state.targets,
        state.triplet, state.virtual_files,
    )
