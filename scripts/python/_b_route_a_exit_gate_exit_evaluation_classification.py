"""Exit evaluation classification."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_b_origin_classification import _classify_governed_b_migration
from _b_route_a_exit_gate_exit_b_origin_classification import _classify_pure_b_origin
from _b_route_a_exit_gate_exit_frozen_candidate_classification import _classify_frozen_exit_task
from _b_route_a_exit_gate_exit_frozen_candidate_classification import _classify_missing_exit_authority
from _b_route_a_exit_gate_exit_frozen_candidate_classification import _validate_frozen_exit_candidate
from typing import Any


def _classify_exit_task_inventory(
    _owner, diagnostics, root_path, master_by_id, back_by_id, gameplay_by_id, task_projections,
    pub_plans, pub_bindings, closure_proofs, frozen_inv, expected_legacy_tasks, expected_legacy_cands,
    expected_legacy_ids, origins_by_id, catalog_task_index_by_id, expected_from_bindings,
    three_way_mismatch_reasons,
):
    source_ref_digests: dict[str, str | None] = {}
    b_origin_tasks: list[dict[str, _owner.Any]] = []
    governed_migrated_to_b: list[dict[str, _owner.Any]] = []
    completed_with_proven_exit_closure: list[dict[str, _owner.Any]] = []
    active_a_blocking_exit: list[dict[str, _owner.Any]] = []
    unknown_or_unproven: list[dict[str, _owner.Any]] = []

    all_task_ids = sorted(
        set(master_by_id)
        | expected_legacy_ids
        | set(origins_by_id)
        | set(catalog_task_index_by_id)
        | set(expected_from_bindings)
    )

    for tid in all_task_ids:
        in_master = tid in master_by_id
        in_back = tid in back_by_id
        in_gameplay = tid in gameplay_by_id
        in_origins = tid in origins_by_id
        in_frozen_a = tid in expected_legacy_ids
        live_status = master_by_id[tid].get("status") if in_master else None

        # Pure B-origin task (created under B, never in frozen-A snapshot).
        section_continues = _classify_pure_b_origin(
            _owner, diagnostics, root_path, tid, pub_plans, pub_bindings, origins_by_id,
            three_way_mismatch_reasons, source_ref_digests, b_origin_tasks, unknown_or_unproven,
            in_master, in_back, in_gameplay, in_origins, in_frozen_a, live_status,
        )
        if section_continues:
            continue

        # Anti-bypass 1: Frozen-A task deleted from Taskmaster tasks.json!
        section_continues = _classify_missing_exit_authority(
            _owner, diagnostics, tid, frozen_inv, unknown_or_unproven, in_master, in_back, in_gameplay,
            in_origins, in_frozen_a, live_status,
        )
        if section_continues:
            continue

        # Legacy task IS in frozen-A snapshot AND in Taskmaster triplet.
        # Case 1: Governed migration to B (valid committed plan_refs + binding_refs + receipt in catalog).
        section_continues = _classify_governed_b_migration(
            _owner, diagnostics, root_path, tid, pub_plans, pub_bindings, origins_by_id,
            three_way_mismatch_reasons, source_ref_digests, governed_migrated_to_b, unknown_or_unproven,
            in_origins, live_status,
        )
        if section_continues:
            continue

        # Legacy task not migrated to B: inspect frozen-A snapshot candidate & definition projection.
        section_continues, blocking_reasons, frozen_def_dg, live_def_dg = _validate_frozen_exit_candidate(
            _owner, diagnostics, task_projections, tid, expected_legacy_tasks, expected_legacy_cands,
            unknown_or_unproven, live_status,
        )
        if section_continues:
            continue

        # Case 2: Explicitly proven exit closure (NEVER satisfied by legacy status == "done" alone!).
        section_continues = _classify_frozen_exit_task(
            _owner, tid, closure_proofs, completed_with_proven_exit_closure, active_a_blocking_exit,
            live_status, blocking_reasons, frozen_def_dg, live_def_dg,
        )
        if section_continues:
            continue
    return source_ref_digests, b_origin_tasks, governed_migrated_to_b, completed_with_proven_exit_closure, active_a_blocking_exit, unknown_or_unproven
