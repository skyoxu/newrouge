"""Input set peer binding refs."""

from __future__ import annotations

from typing import Any


def _observe_peer_implementation_refs(
    _owner,
    pobjs,
    observations,
    sealed_digests,
    b_is_comm,
    items,
    sealed_log_paths,
    entity_id,
    candidate_overlay,
    extra_contract_refs,
    extra_overlay_refs,
    extra_adr_refs,
):
    for obj in pobjs:
        tref = obj.get("target_ref")
        if type(tref) is dict:
            owner = tref["owner"]
            if owner == "contract":
                extra_contract_refs.append(tref["ref"])
            elif owner == "overlay":
                extra_overlay_refs.append(tref["ref"])
            elif owner == "adr":
                extra_adr_refs.append(tref["ref"])
            else:
                _owner._observe_owned_ref_items(
                    tref,
                    observations=observations,
                    sealed_digests=sealed_digests,
                    allow_sealed_logs=b_is_comm,
                    category=f"binding_target:{owner}",
                    return_stage="4",
                    committed=b_is_comm,
                    items=items,
                    sealed_log_paths=sealed_log_paths,
                    entity_id=entity_id,
                    candidate_overlay=candidate_overlay if not b_is_comm else None,
                )


def _observe_peer_catalog_bindings(
    _owner,
    peer_cat,
    peer_tid,
    cand_doc_active,
    observations,
    sealed_digests,
    items,
    sealed_log_paths,
    entity_id,
    candidate_overlay,
    extra_contract_refs,
    extra_overlay_refs,
    extra_adr_refs,
):
    peer_bindings_proj: list[dict[str, Any]] = []
    peer_max_stage = "3C"
    peer_uses_cand = False
    seen_peer_plans: set[str] = set()
    for pbref in sorted(peer_cat["binding_refs"], key=_owner.resolver._plan_ref_sort_key):
        if cand_doc_active is not None and pbref["entity_id"] == cand_doc_active["plan_id"]:
            pbdoc = cand_doc_active
            peer_uses_cand = True
            b_is_comm = False
        else:
            pbdoc = _owner.resolver._load_formal_json(observations, pbref)
            b_is_comm = True
        seen_peer_plans.add(pbdoc["plan_id"])
        pmap = next((m for m in pbdoc["task_mappings"] if m["task_id"] == peer_tid), None)
        pobjs = [o for o in pbdoc["implementation_objects"] if peer_tid in o["responsible_task_ids"]]
        _observe_peer_implementation_refs(_owner,
            pobjs, observations, sealed_digests, b_is_comm, items, sealed_log_paths,
            entity_id, candidate_overlay, extra_contract_refs, extra_overlay_refs, extra_adr_refs,
        )
        if pbdoc["stage"] in _owner.STAGE_RANK and _owner.STAGE_RANK[pbdoc["stage"]] > _owner.STAGE_RANK[peer_max_stage]:
            peer_max_stage = pbdoc["stage"]
        peer_bindings_proj.append(
            {
                "plan_ref": pbdoc["plan_ref"],
                "task_mapping": pmap,
                "implementation_objects": pobjs,
            }
        )
    return peer_bindings_proj, peer_uses_cand, peer_max_stage, seen_peer_plans


def _include_peer_candidate_without_catalog_ref(
    _owner,
    cand_doc_active,
    seen_peer_plans,
    peer_tid,
    peer_bindings_proj,
    peer_uses_cand,
    peer_max_stage,
    observations,
    sealed_digests,
    items,
    sealed_log_paths,
    entity_id,
    candidate_overlay,
    extra_contract_refs,
    extra_overlay_refs,
    extra_adr_refs,
):
    if (
        cand_doc_active is not None
        and cand_doc_active["plan_id"] not in seen_peer_plans
        and any(m["task_id"] == peer_tid for m in cand_doc_active["task_mappings"])
    ):
        peer_uses_cand = True
        pmap = next(m for m in cand_doc_active["task_mappings"] if m["task_id"] == peer_tid)
        pobjs = [
            o for o in cand_doc_active["implementation_objects"] if peer_tid in o["responsible_task_ids"]
        ]
        _observe_peer_implementation_refs(_owner,
            pobjs, observations, sealed_digests, False, items, sealed_log_paths, entity_id,
            candidate_overlay, extra_contract_refs, extra_overlay_refs, extra_adr_refs,
        )
        if (
            cand_doc_active["stage"] in _owner.STAGE_RANK
            and _owner.STAGE_RANK[cand_doc_active["stage"]] > _owner.STAGE_RANK[peer_max_stage]
        ):
            peer_max_stage = cand_doc_active["stage"]
        peer_bindings_proj.append(
            {
                "plan_ref": cand_doc_active["plan_ref"],
                "task_mapping": pmap,
                "implementation_objects": pobjs,
            }
        )
    return peer_uses_cand, peer_max_stage
