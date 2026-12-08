"""Scope pre task proof."""

from __future__ import annotations

from _b_route_reward_scope_inventory_scope_legacy_task_inventory import _inventory_legacy_scope_tasks
from _b_route_reward_scope_inventory_scope_legacy_task_inventory import _verify_scope_mature_task_refs
from _b_route_reward_scope_inventory_scope_pre_task_report import _build_pre_task_scope_proof
from _b_route_reward_scope_inventory_scope_unplanned_changes import _detect_unplanned_scope_witnesses
from pathlib import Path
from typing import Any


def _audit_ac4_pre_task_proof(_owner, root: Path, parsed_json: dict[str, Any], diagnostics: list[dict[str, Any]], *, post_adoption_ctx: dict[str, Any] | None) -> dict[str, Any]:
    post_active, governed_b_ids_allowed, master_tasks, back_list, gp_list, status_counts, legacy_status_counts, master_by_tid, missing_ref_ids, broken_ref_checks = _inventory_legacy_scope_tasks(
        _owner, post_adoption_ctx, parsed_json,
    )

    mature_tasks_deleted = _verify_scope_mature_task_refs(
        _owner, master_tasks, back_list, gp_list, status_counts, legacy_status_counts, master_by_tid,
        missing_ref_ids, broken_ref_checks, diagnostics,
    )

    # Detect premature dedicated change Task, any un-governed id > 133 row, or fake witness Task across all three triplet files.
    (premature_task_hits, fake_witness_hits, post_adoption_governed_b_task_ids) = _detect_unplanned_scope_witnesses(
        _owner, post_active, governed_b_ids_allowed, master_tasks, back_list, gp_list, diagnostics,
    )

    return _build_pre_task_scope_proof(
        _owner, post_active, post_adoption_ctx, master_tasks, back_list, gp_list, status_counts,
        master_by_tid, broken_ref_checks, mature_tasks_deleted, diagnostics, premature_task_hits,
        fake_witness_hits, post_adoption_governed_b_task_ids, root,
    )
