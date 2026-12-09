"""Legacy preservation."""

from __future__ import annotations

from _b_route_reward_incremental_binding_legacy_manifest_reuse import _verify_manifest_reuse_and_no_legacy_bindings
from _b_route_reward_incremental_binding_legacy_manifest_reuse import _verify_scope_inventory_reference_slice
from _b_route_reward_incremental_binding_legacy_task_cycle import _verify_existing_reward_tasks_remain_a
from _b_route_reward_incremental_binding_legacy_task_cycle import _verify_retained_task_triplet
from pathlib import Path
from typing import Any


def _verify_incremental_b_task_bindings(
    _owner, diagnostics, master_by_id, back_by_tid, gameplay_by_tid, bindings_clean, active_binding_doc,
    plan_id,
):
    mapped_b_tids = sorted(
        m["task_id"]
        for m in ((active_binding_doc.get("task_mappings") or []) if isinstance(active_binding_doc, dict) else [])
        if isinstance(m, dict) and type(m.get("task_id")) is int
    )
    not_mechanical_four_split = len(mapped_b_tids) == 2 and len(mapped_b_tids) != 4 and bindings_clean
    prod_ok = (
        _owner.EXPECTED_PRODUCER_TASK_ID in mapped_b_tids
        and _owner.EXPECTED_PRODUCER_TASK_ID in master_by_id
        and (_owner.EXPECTED_PRODUCER_TASK_ID in back_by_tid or _owner.EXPECTED_PRODUCER_TASK_ID in gameplay_by_tid)
        and master_by_id[_owner.EXPECTED_PRODUCER_TASK_ID].get("status") in _owner.ALLOWED_GOVERNED_STATUSES
        and set(master_by_id[_owner.EXPECTED_PRODUCER_TASK_ID].get("dependencies") or []) >= {84, 114}
    )
    cons_ok = (
        _owner.EXPECTED_CONSUMER_TASK_ID in mapped_b_tids
        and _owner.EXPECTED_CONSUMER_TASK_ID in master_by_id
        and _owner.EXPECTED_CONSUMER_TASK_ID in gameplay_by_tid
        and master_by_id[_owner.EXPECTED_CONSUMER_TASK_ID].get("status") in _owner.ALLOWED_GOVERNED_STATUSES
        and set(master_by_id[_owner.EXPECTED_CONSUMER_TASK_ID].get("dependencies") or []) >= {61, 83, 85, 115, 128, _owner.EXPECTED_PRODUCER_TASK_ID}
    )
    if not (not_mechanical_four_split and prod_ok and cons_ok):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.BUNDLE,
            plan_id,
            {
                "incremental_b_task_ids": [_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID],
                "not_mechanical_four_split": True,
                "producer_in_view": True,
                "consumer_in_gameplay": True,
            },
            {
                "mapped_b_task_ids": mapped_b_tids,
                "bindings_clean": bindings_clean,
                "producer_ok": prod_ok,
                "consumer_ok": cons_ok,
            },
            _owner.ORIGINS_PATH,
        ))
    return mapped_b_tids, not_mechanical_four_split


def _summarize_legacy_and_incremental_preservation(
    _owner, start_len, diagnostics, back_rows, gameplay_rows, master_by_id, legacy_ids, legacy_done,
    legacy_cancelled, legacy_reward_preserved, mvg_preserved, bindings_clean, baseline_ref_slice_ok,
    mapped_b_tids, not_mechanical_four_split,
):
    ac1_old_done_guards_ok = bool(bindings_clean and baseline_ref_slice_ok and legacy_reward_preserved)
    return (
        {
            "ok": len(diagnostics) == start_len,
            "legacy_master_count": len(legacy_ids),
            "legacy_done_count": legacy_done,
            "legacy_cancelled_count": legacy_cancelled,
            "legacy_reward_reference_ids": list(_owner.LEGACY_REWARD_TASK_IDS),
            "legacy_reward_preserved": legacy_reward_preserved,
            "baseline_reference_slice_verified": baseline_ref_slice_ok,
            "bindings_no_four_split_no_legacy_rewrite": bindings_clean,
            "mvg_baselines_preserved": mvg_preserved,
            "incremental_b_task_ids": mapped_b_tids,
            "incremental_task_count": len(mapped_b_tids),
            "not_mechanical_four_split": not_mechanical_four_split,
            "old_done_satisfies_new_obligations": not ac1_old_done_guards_ok,
        },
        master_by_id,
        back_rows,
        gameplay_rows,
        mapped_b_tids,
        ac1_old_done_guards_ok,
    )


def _verify_ac1_incremental_gap_and_legacy_preservation(_owner, root: Path, plan_id: str, origins_doc: dict[str, Any] | None, b1_doc: dict[str, Any] | None, b2_doc: dict[str, Any] | None, active_binding_doc: dict[str, Any] | None, manifests_by_path: dict[str, dict[str, Any]], diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[int, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[int], bool]:
    start_len = len(diagnostics)

    back_rows, gameplay_rows, master_by_id, back_by_tid, gameplay_by_tid, legacy_ids, legacy_done, legacy_cancelled = _verify_retained_task_triplet(
        _owner, diagnostics, root,
    )

    legacy_reward_preserved = _verify_existing_reward_tasks_remain_a(
        _owner, diagnostics, master_by_id, back_by_tid, gameplay_by_tid, origins_doc,
    )

    # Cumulative MVG retention across m1-critical.json, m1-full.json, reward-pilot.json
    mvg_preserved, bindings_clean = _verify_manifest_reuse_and_no_legacy_bindings(
        _owner, diagnostics, manifests_by_path, b1_doc, b2_doc, active_binding_doc,
    )

    # Verify legacy 1..133 reference tasks match committed Story 5.1 reward-scope-baseline.v1.json
    baseline_ref_slice_ok = _verify_scope_inventory_reference_slice(_owner, diagnostics, root, master_by_id)

    mapped_b_tids, not_mechanical_four_split = _verify_incremental_b_task_bindings(
        _owner, diagnostics, master_by_id, back_by_tid, gameplay_by_tid, bindings_clean, active_binding_doc,
        plan_id,
    )

    return _summarize_legacy_and_incremental_preservation(
        _owner, start_len, diagnostics, back_rows, gameplay_rows, master_by_id, legacy_ids, legacy_done,
        legacy_cancelled, legacy_reward_preserved, mvg_preserved, bindings_clean, baseline_ref_slice_ok,
        mapped_b_tids, not_mechanical_four_split,
    )
