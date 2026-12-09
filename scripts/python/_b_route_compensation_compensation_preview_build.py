"""Compensation preview build."""

from __future__ import annotations

from _b_route_compensation_compensation_actual_targets import _derive_compensation_targets
from _b_route_compensation_compensation_allocations import _allocate_compensation_plan_revision
from _b_route_compensation_compensation_binding_and_observations import _verify_selected_binding_and_current_observations
from _b_route_compensation_compensation_current_bundle import _read_compensation_selection_bundle
from _b_route_compensation_compensation_frozen_claim import _seal_compensation_preview
from _b_route_compensation_compensation_proven_plan import _verify_compensation_selected_plan


def build(_owner, root, request, *, allocations, review_profile):
    """Read actual current formal bytes and derive the whole preview and scope."""
    root, inventory, original, snapshot, catalog_raw, bundle, catalog, plan_id = _read_compensation_selection_bundle(
        _owner, root, request, review_profile,
    )
    # Historical semantics need their own actual publication evidence, not
    # merely a schema-valid orphan or an old file referenced by a caller.
    current_refs, binding_refs, current_bindings, current_ref, current, selected_ref, selected = _verify_compensation_selected_plan(
        _owner, root, request, original, snapshot, bundle, catalog, plan_id,
    )
    selected_binding_ref, current_binding, selected_binding = _verify_selected_binding_and_current_observations(
        _owner, request, original, snapshot, bundle, plan_id, current_bindings,
    )
    (task_ids, all_plans, proposed, plan) = _allocate_compensation_plan_revision(
        _owner, request, inventory, snapshot, bundle, plan_id, current_refs, current_ref, current, selected,
        current_binding, allocations,
    )
    targets, scope_ids, task_docs, task_raw = _derive_compensation_targets(
        _owner, original, snapshot, bundle, catalog, plan_id, selected_binding, task_ids, all_plans,
        proposed, plan,
    )
    # Keep raw Task bytes in the review subject; receipt consumption uses the
    # established Task projection so lawful status progress stays possible.
    return _seal_compensation_preview(
        _owner, request, inventory, original, snapshot, catalog_raw, bundle, plan_id, current_refs,
        binding_refs, selected_ref, selected_binding_ref, proposed, targets, scope_ids, task_docs,
        task_raw,
    )
