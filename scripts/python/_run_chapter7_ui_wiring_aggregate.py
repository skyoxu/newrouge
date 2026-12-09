"""Combine governed results while retaining individual slice evidence."""

from __future__ import annotations

from typing import Any
from types import SimpleNamespace


def _collect_slice_results(slice_results, norm_slices, norm_flow_id):
    all_ok = all(bool(r.get('ok')) for r in slice_results)
    merged_tids = sorted({int(t) for r in slice_results for t in (r.get('target_task_ids') or [])})
    verified_items = [item for r in slice_results for item in (r.get('verified_items') or [])]
    pending_items = [item for r in slice_results for item in (r.get('pending_items') or [])]
    manual_items = [item for r in slice_results for item in (r.get('manual_items') or [])]
    blocked_items = [item for r in slice_results for item in (r.get('blocked_items') or [])]
    reused_obls = [item for r in slice_results for item in (r.get('reused_ui_obligations') or [])]
    rejected_ev = [item for r in slice_results for item in (r.get('rejected_evidence') or [])]
    gap_routing = [item for r in slice_results for item in (r.get('governed_gap_routing') or [])]
    diagnostics = [d for r in slice_results for d in (r.get('diagnostics') or [])]
    ops: list[dict[str, Any]] = []
    plan_ids: list[str] = []
    for r in slice_results:
        deltas = r.get('proposed_governed_deltas')
        if isinstance(deltas, dict):
            ops.extend(deltas.get('operations') or [])
            for pid in deltas.get('plan_ids') or []:
                if pid not in plan_ids:
                    plan_ids.append(pid)
    first = slice_results[0]
    proposed_deltas = None
    if ops:
        proposed_deltas = {
            'schema_version': 'newrouge.b-route-task-change-intents.v1',
            'compatible_with': ['b-route-task-preview', 'b-route-task-compile'],
            'task_triplet_written': False,
            'permanent_ids_allocated': False,
            'mature_done_status_preserved': True,
            'plan_ids': plan_ids,
            'target_slice': norm_slices[0] if norm_slices else None,
            'target_slices': list(norm_slices),
            'target_flow_id': norm_flow_id or first.get('target_flow_id'),
            'operations': ops,
        }
    return SimpleNamespace(all_ok=all_ok, merged_tids=merged_tids, verified_items=verified_items, pending_items=pending_items, manual_items=manual_items, blocked_items=blocked_items, reused_obls=reused_obls, rejected_ev=rejected_ev, gap_routing=gap_routing, diagnostics=diagnostics, first=first, proposed_deltas=proposed_deltas)



def _write_merged_slice(slice_results, norm_slices, norm_flow_id, merged):
    return {
        'schema_version': merged.first.get('schema_version'),
        'ok': merged.all_ok,
        'route': 'B' if merged.all_ok else 'blocked',
        'legacy_a_passthrough': False,
        'target_slice': norm_slices[0] if norm_slices else merged.first.get('target_slice'),
        'target_slices': list(norm_slices),
        'target_flow_id': norm_flow_id or merged.first.get('target_flow_id'),
        'target_task_ids': merged.merged_tids,
        'ui_applicability': (
            'not_applicable'
            if all(r.get('ui_applicability') == 'not_applicable' for r in slice_results)
            else 'applicable'
        ),
        'reason_code': 'ok' if merged.all_ok else next((r.get('reason_code') for r in slice_results if not r.get('ok')), 'conflict'),
        'reason': 'target_slices_evaluated' if merged.all_ok else 'target_slice_chapter7_blocked',
        'return_stage': None if merged.all_ok else next((r.get('return_stage') for r in slice_results if r.get('return_stage')), '4'),
        'per_slice_results': slice_results,
        'verified_items': merged.verified_items,
        'pending_items': merged.pending_items,
        'manual_items': merged.manual_items,
        'blocked_items': merged.blocked_items,
        'reused_ui_obligations': merged.reused_obls,
        'rejected_evidence': merged.rejected_ev,
        'governed_gap_routing': merged.gap_routing,
        'proposed_governed_deltas': merged.proposed_deltas,
        'native_scene_manual_regions_preserved': all(bool(r.get('native_scene_manual_regions_preserved', True)) for r in slice_results),
        'diagnostics': merged.diagnostics,
        'flow_all_required_obligations_completed': False,
        'flow_completed': False,
        'cumulative_milestone_completed': False,
        'downstream_flow_obligations_preserved': True,
        'cumulative_milestone_obligations_preserved': True,
        'task_triplet_written': False,
        'global_knowledge_refresh': 'not_performed',
        'runtime_verified': False,
        'default_b_enabled': False,
        'handoff': {
            'schema_version': 'newrouge.b-route-chapter7-handoff.v1',
            'target_slice': norm_slices[0] if norm_slices else merged.first.get('target_slice'),
            'target_slices': list(norm_slices),
            'target_flow_id': norm_flow_id or merged.first.get('target_flow_id'),
            'target_task_ids': merged.merged_tids,
            'ui_applicability': (
                'not_applicable'
                if all(r.get('ui_applicability') == 'not_applicable' for r in slice_results)
                else 'applicable'
            ),
            'verified_items': merged.verified_items,
            'pending_items': merged.pending_items,
            'manual_items': merged.manual_items,
            'blocked_items': merged.blocked_items,
            'reused_ui_obligations': merged.reused_obls,
            'governed_gap_routing': merged.gap_routing,
            'proposed_governed_deltas': merged.proposed_deltas,
            'downstream_flow_obligations_preserved': True,
            'cumulative_milestone_obligations_preserved': True,
            'flow_all_required_obligations_completed': False,
            'flow_completed': False,
            'cumulative_milestone_completed': False,
            'global_knowledge_refresh': 'not_performed',
            'runtime_verified': False,
            'default_b_enabled': False,
        },
    }


def _aggregate_b_route_slice_results(
    m,
    *,
    slice_results: list[dict[str, Any]],
    norm_slices: list[str],
    norm_flow_id: str,
) -> dict[str, Any]:
    if len(slice_results) == 1:
        single = dict(slice_results[0])
        single.setdefault('target_slices', list(norm_slices))
        return single

    merged = _collect_slice_results(slice_results, norm_slices, norm_flow_id)
    return _write_merged_slice(slice_results, norm_slices, norm_flow_id, merged)
