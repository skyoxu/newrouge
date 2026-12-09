"""Task preview preview inventory."""

from __future__ import annotations

from typing import Any
import _b_route_task_preview_preview_auto_reuse as _preview_auto_reuse
import _b_route_task_preview_preview_existing_coverage as _preview_existing_coverage
import _b_route_task_preview_preview_explicit_deltas as _preview_explicit_deltas
import _b_route_task_preview_preview_gap_candidates as _preview_gap_candidates
import _b_route_task_preview_preview_requirements as _preview_requirements


def _finish_preview_delta_inventory(
    _owner, deltas_back, deltas_gameplay, retired_existing_tasks, split_source_tasks,
    absorbed_merge_source_tasks, real_gaps, obligations, other_verification_items,
    other_verification_refs, deferred_items, non_task_sinks_inventory,
):
    create_like = [d for d in deltas_back + deltas_gameplay if d["action"] in ("create", "split")]
    if len(create_like) > 1:
        _owner.normalizer.disambiguate_duplicate_titles(create_like)

    all_deltas = deltas_back + deltas_gameplay
    action_counts = {action: 0 for action in sorted(_owner.ALLOWED_ACTIONS)}
    for d in all_deltas:
        action_counts[d["action"]] = action_counts.get(d["action"], 0) + 1

    removed_existing_tids = retired_existing_tasks | split_source_tasks | absorbed_merge_source_tasks

    return {
        "view_deltas": {"back": deltas_back, "gameplay": deltas_gameplay},
        "all_deltas": all_deltas,
        "removed_existing_tids": removed_existing_tids,
        "action_counts": action_counts,
        "real_gaps": real_gaps,
        "obligations": obligations,
        "other_verification_items": other_verification_items,
        "other_verification_refs": other_verification_refs,
        "deferred_items": deferred_items,
        "non_task_sinks_inventory": non_task_sinks_inventory,
    }


def _inventory_and_plan_deltas(
    _owner, *, plan: dict[str, Any], plan_ref: dict[str, Any],
    flows_by_id: dict[str, dict[str, Any]], dispositions: dict[str, Any], triplet: dict[str, Any],
    existing_binding: dict[str, Any] | None, manifest_info: dict[str, Any] | None,
    change_intents: dict[str, Any] | None, ledger_blocks: dict[str, Any],
) -> dict[str, Any]:
    (plan_id, req_by_id, ver_by_id, impl_def_req_ids, obligations, flow_obligation_id,
     flow_plan_reqs_map, other_ver_obligation_id, other_verification_items, other_verification_refs,
     deferred_items, non_task_sinks_inventory) = _preview_requirements._inventory_committed_requirements(_owner, plan, dispositions, flows_by_id)
    existing_task_coverage = _preview_existing_coverage._index_existing_task_coverage(_owner,
        existing_binding, flow_obligation_id, flow_plan_reqs_map, flows_by_id, impl_def_req_ids, other_ver_obligation_id, triplet, ver_by_id,
    )
    # 3. Apply explicit --change-intents first (if provided), tracking covered flows/reqs/obls/parts.
    deltas_back: list[dict[str, Any]] = []
    deltas_gameplay: list[dict[str, Any]] = []
    covered_reqs: set[str] = set()
    covered_flows: set[str] = set()
    covered_obls: set[str] = set()
    covered_parts_by_flow: dict[str, set[str]] = {}
    handled_existing_tasks: set[tuple[str, int]] = set()
    retired_existing_tasks: set[int] = set()
    split_source_tasks: set[int] = set()
    absorbed_merge_source_tasks: set[int] = set()
    updated_ops_by_tid: dict[int, dict[str, Any]] = {}
    used_candidate_keys: set[str] = set(change_intents["seen_candidate_keys"]) if change_intents else set()
    used_business_ids: set[str] = (
        set(change_intents["seen_business_ids"])
        if change_intents
        else (set(triplet["back_by_bid"]) | set(triplet["gameplay_by_bid"]))
    )
    def append_delta(delta: dict[str, Any]) -> None:
        if delta["view"] == "gameplay":
            deltas_gameplay.append(delta)
        else:
            deltas_back.append(delta)
    _preview_explicit_deltas._record_explicit_preview_deltas(_owner,
        change_intents, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, existing_task_coverage,
        flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id, handled_existing_tasks, triplet, impl_def_req_ids,
        updated_ops_by_tid, ver_by_id, ledger_blocks, plan_id, split_source_tasks, absorbed_merge_source_tasks, retired_existing_tasks,
    )
    _preview_auto_reuse._record_implied_reuse_deltas(_owner,
        append_delta, existing_task_coverage, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
        handled_existing_tasks, flow_obligation_id, flow_plan_reqs_map, flows_by_id,
        other_ver_obligation_id, plan_ref, retired_existing_tasks, triplet, ver_by_id,
    )
    # Check cumulative MVG baseline non-weakening against resulting explicit + reused active mappings
    # BEFORE auto-gap creation (so unreplaced retire/split/merge/update weakening cannot be masked).
    _owner._check_mvg_baseline_non_weakening(
        manifest_info=manifest_info,
        change_intents=change_intents,
        plan_req_ids=set(req_by_id),
        flow_obligation_id=flow_obligation_id,
        explicit_and_reused_deltas=deltas_back + deltas_gameplay,
        retired_tids=retired_existing_tasks,
        split_source_tids=split_source_tasks,
        absorbed_merge_source_tids=absorbed_merge_source_tasks,
        updated_ops_by_tid=updated_ops_by_tid,
    )
    real_gaps = _preview_gap_candidates._fill_preview_implementation_gaps(_owner,
        plan_id, flow_obligation_id, flow_plan_reqs_map, flows_by_id, ledger_blocks, plan_ref, req_by_id,
        covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, used_candidate_keys, used_business_ids,
        append_delta, other_verification_items,
    )
    return _finish_preview_delta_inventory(_owner,
        deltas_back, deltas_gameplay, retired_existing_tasks, split_source_tasks, absorbed_merge_source_tasks,
        real_gaps, obligations, other_verification_items, other_verification_refs, deferred_items, non_task_sinks_inventory,
    )
