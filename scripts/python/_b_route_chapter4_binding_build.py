"""Chapter4 binding build."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter4_binding_build_eligibility as _build_eligibility
import _b_route_chapter4_binding_build_frozen as _build_frozen
import _b_route_chapter4_binding_build_inputs as _build_inputs
import _b_route_chapter4_binding_build_records as _build_records
import _b_route_chapter4_binding_build_targets as _build_targets


def build(
    _owner,
    root: Path,
    request: dict[str, Any],
    *,
    allocations: dict[str, Any] | None,
    inventory_ops: list[dict[str, Any]] | None,
    read_operation_id: str | None,
    saved_public_sync: list[dict[str, Any]] | None,
    _held_scopes: set[str] | None,
) -> tuple[Chapter4Snapshot, dict[str, Any], dict[str, Any]]:
    """Revalidate committed 3B+3C/4, Story 3.3 B-route eligibility, and build frozen Stage-4 operation."""
    root, operation_id, plan_id, scope_id = _build_inputs._validate_stage4_build_request(_owner, root, request)
    snapshot = _owner.Chapter4Snapshot(root)
    pre_sync_overrides, committed = _build_inputs._read_committed_stage4(_owner,
        root, saved_public_sync, scope_id, read_operation_id, _held_scopes,
    )
    (catalog, catalog_raw, current_origins, origins_raw, plan, plan_ref, prior_binding,
     prior_binding_ref, affected_existing_heads) = _build_inputs._read_stage4_published_records(_owner, root, snapshot, committed, plan_id, scope_id)
    _owner._check_source_alignment(root, plan, prior_binding)
    triplet, conserved_task_ids = _build_inputs._load_conserved_stage4_tasks(_owner,
        snapshot, prior_binding, prior_binding_ref, plan_id,
    )
    _build_eligibility._verify_conserved_stage4_origins(_owner, root, read_operation_id, pre_sync_overrides, conserved_task_ids, plan_id)
    _build_eligibility._verify_requested_stage4_tasks(_owner,
        root, request, read_operation_id, conserved_task_ids, prior_binding_ref, plan_id,
    )
    # 4. Prepare explicit public changes (contracts, EventTypes.cs, overlays) in memory.
    public_changes = request.get("public_changes")
    sync_entries, virtual_files, event_types_map = _owner._prepare_public_sync_entries(
        root=root,
        public_changes=public_changes,
        saved_public_sync=saved_public_sync,
    )
    public_sync_path_set = {row["path"] for row in sync_entries}
    binding_revision = _build_records._next_stage4_revision(_owner,
        root, inventory_ops, prior_binding, operation_id, plan_id, allocations,
    )
    (stage4_binding, chapter7_required, binding_path, binding_raw, updated_origins,
     origins_path, origins_after_raw) = _build_records._serialize_stage4_records(_owner,
        root, request, plan, plan_id, plan_ref, prior_binding, catalog, binding_revision,
        virtual_files, event_types_map, current_origins, conserved_task_ids,
    )
    carried_log_digests = _build_records._pin_stage4_authorities(_owner,
        snapshot, public_sync_path_set, plan, stage4_binding, updated_origins,
    )
    triplet_sync_reqs = list((public_changes or {}).get("triplet_ref_sync") or [])
    targets = _build_targets._immutable_stage4_targets(_owner,
        root, allocations, binding_path, stage4_binding, binding_raw,
        origins_path, origins_raw, updated_origins, origins_after_raw,
    )
    compiled_join, triplet_before_proj, triplet_after_proj = _build_targets._append_triplet_projection_targets(_owner,
        root, targets, triplet, triplet_sync_reqs, event_types_map, conserved_task_ids, binding_path, virtual_files,
    )
    proposed_allocations = _build_targets._freeze_stage4_allocations(_owner,
        triplet, conserved_task_ids, plan_id, plan, binding_revision, updated_origins, operation_id, allocations,
    )
    old_scope_ids, new_scope_ids, scope_ids = _build_frozen._resolve_stage4_scopes(_owner,
        scope_id, affected_existing_heads, targets, public_sync_path_set, plan_id, plan, conserved_task_ids,
    )
    authority_refs = _build_frozen._collect_frozen_authority_refs(_owner,
        targets, public_sync_path_set, snapshot, carried_log_digests, sync_entries,
    )
    frozen = _build_frozen._freeze_stage4_operation(_owner,
        root, catalog_raw, pre_sync_overrides, triplet, scope_id, request, proposed_allocations,
        scope_ids, authority_refs, targets, plan_id, prior_binding_ref, plan_ref, old_scope_ids,
        new_scope_ids, sync_entries, chapter7_required, triplet_before_proj, triplet_after_proj,
    )
    _build_frozen._verify_prospective_stage4_bundle(_owner,
        root, targets, catalog_raw, virtual_files, compiled_join, catalog, operation_id, frozen,
    )
    semantics = _owner.extract_stage4_semantics(plan, stage4_binding)
    snapshot.verify()
    return snapshot, frozen, semantics
