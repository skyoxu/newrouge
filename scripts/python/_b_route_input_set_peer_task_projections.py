"""Input set peer task projections."""

from __future__ import annotations

import _b_route_input_set_peer_binding_refs as _peer_binding_refs


def _record_flow_peer_task_projection(_owner, peer_tid, master_tasks, back_by_tid, gameplay_by_tid, items):
    peer_proj = _owner._task_projection_bundle(
        peer_tid,
        master_tasks=master_tasks,
        back_by_tid=back_by_tid,
        gameplay_by_tid=gameplay_by_tid,
    )
    items[("flow_peer_task", f"flow_peer:task:{peer_tid}")] = _owner._make_item(
        category="flow_peer_task",
        locator=f"flow_peer:task:{peer_tid}",
        raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(peer_proj)),
        normalization_mode="task_definition_projection",
        codec_version=_owner.codec.PROJECTION_CODEC,
        normalized_digest=_owner.codec.canonical_digest(peer_proj),
        return_stage="3C",
        details={"task_id": peer_tid},
    )


def _record_peer_producer_projection(_owner, peer_tid, peer_cat, peer_bindings_proj, peer_max_stage, peer_uses_cand, items):
    prod_payload = {
        "task_id": peer_tid,
        "plan_refs": sorted(peer_cat["plan_refs"], key=_owner.resolver._plan_ref_sort_key),
        "bindings": peer_bindings_proj,
    }
    items[("dependency_producer", f"dependency_producer:task:{peer_tid}")] = _owner._make_item(
        category="dependency_producer",
        locator=f"dependency_producer:task:{peer_tid}",
        raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(prod_payload)),
        normalization_mode="dependency_producer_projection",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=_owner.codec.canonical_digest(prod_payload),
        return_stage=peer_max_stage,
        committed=(not peer_uses_cand),
        details={"task_id": peer_tid},
    )


def _observe_governed_peer_task_inputs(
    _owner,
    catalog,
    task_id,
    transitive_deps,
    flow_peer_task_ids,
    master_tasks,
    back_by_tid,
    gameplay_by_tid,
    observations,
    items,
    entity_id,
    extra_adr_refs,
    extra_overlay_refs,
    extra_contract_refs,
    cand_doc_active,
    candidate_overlay,
    sealed_digests,
    sealed_log_paths,
):
    catalog_task_by_id = {r["task_id"]: r for r in catalog["task_index"]}
    related_peer_ids = sorted((set(transitive_deps) | flow_peer_task_ids) - {task_id})
    for peer_tid in related_peer_ids:
        if peer_tid not in transitive_deps:
            _record_flow_peer_task_projection(_owner, peer_tid, master_tasks, back_by_tid, gameplay_by_tid, items)
        peer_cat = catalog_task_by_id.get(peer_tid)
        if peer_cat is not None:
            peer_bindings_proj, peer_uses_cand, peer_max_stage, seen_peer_plans = _peer_binding_refs._observe_peer_catalog_bindings(_owner,
                peer_cat, peer_tid, cand_doc_active, observations, sealed_digests, items,
                sealed_log_paths, entity_id, candidate_overlay, extra_contract_refs, extra_overlay_refs, extra_adr_refs,
            )
            peer_uses_cand, peer_max_stage = _peer_binding_refs._include_peer_candidate_without_catalog_ref(_owner,
                cand_doc_active, seen_peer_plans, peer_tid, peer_bindings_proj, peer_uses_cand,
                peer_max_stage, observations, sealed_digests, items, sealed_log_paths, entity_id,
                candidate_overlay, extra_contract_refs, extra_overlay_refs, extra_adr_refs,
            )
            _record_peer_producer_projection(_owner,
                peer_tid, peer_cat, peer_bindings_proj, peer_max_stage, peer_uses_cand, items,
            )
