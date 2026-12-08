"""Task preview preview explicit deltas."""

from __future__ import annotations

import _b_route_task_preview_preview_delta_candidates as _preview_delta_candidates
import _b_route_task_preview_preview_delta_merges as _preview_delta_merges
import _b_route_task_preview_preview_delta_updates as _preview_delta_updates


def _record_explicit_preview_deltas(
    _owner, change_intents, append_delta, covered_reqs, covered_flows, covered_obls,
    covered_parts_by_flow, existing_task_coverage, flow_obligation_id, flows_by_id,
    other_ver_obligation_id, plan_ref, req_by_id, handled_existing_tasks, triplet,
    impl_def_req_ids, updated_ops_by_tid, ver_by_id, ledger_blocks, plan_id, split_source_tasks,
    absorbed_merge_source_tasks, retired_existing_tasks,
):
    if change_intents is not None:
        for op in change_intents["operations"]:
            action = op["action"]
            if action == "reuse":
                _preview_delta_updates._record_explicit_reuse_delta(_owner,
                    op, append_delta, change_intents, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, existing_task_coverage, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id, handled_existing_tasks, triplet,
                )
            elif action == "update":
                _preview_delta_updates._record_explicit_update_delta(_owner,
                    op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, existing_task_coverage, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id, handled_existing_tasks, impl_def_req_ids, updated_ops_by_tid, ver_by_id,
                )
            elif action == "create":
                _preview_delta_candidates._record_explicit_create_delta(_owner,
                    op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id, impl_def_req_ids, ledger_blocks, plan_id, ver_by_id,
                )
            elif action == "split":
                _preview_delta_candidates._record_explicit_split_deltas(_owner,
                    op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id, impl_def_req_ids, ledger_blocks, plan_id, ver_by_id, handled_existing_tasks, split_source_tasks, triplet,
                )
            elif action == "merge":
                _preview_delta_merges._record_explicit_merge_delta(_owner,
                    op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, existing_task_coverage, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id, handled_existing_tasks, impl_def_req_ids, ver_by_id, ledger_blocks, plan_id, triplet, absorbed_merge_source_tasks,
                )
            elif action == "retire":
                _preview_delta_updates._record_explicit_retire_delta(_owner,
                    op, append_delta, existing_task_coverage, handled_existing_tasks, plan_ref, retired_existing_tasks,
                )
