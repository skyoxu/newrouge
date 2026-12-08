"""Defect routing repair candidate create."""

from __future__ import annotations

from typing import Any


def _accept_new_repair_delta(
    _owner, state, idx, delta, action, prop_title, prop_resps, prop_flows, prop_reqs, new_reqs,
    prop_parts, prop_roles, prop_role,
):
    genuinely_new_reqs, combined_prop_reqs, dup_match = _discover_semantic_repair_duplicate(_owner,
        state, prop_title, prop_resps, prop_flows, prop_reqs, new_reqs, prop_parts, prop_roles, prop_role,
    )
    if dup_match is not None:
        state.synonymous_duplicates.append(dup_match)
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.DUPLICATE_OWNER,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected={"synonymous_duplicate_repair_task": False, "repair_owning_task_id": dup_match["existing_task_id"], "return_stage": "3C"},
                actual={**dup_match, "return_stage": "3C"},
                resume_ref=_owner.task_resolver.TRIPLET["back"],
            )
        )
        return

    if not (genuinely_new_reqs or prop_resps):
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected={"genuine_new_responsibility_for_create": True, "return_stage": "3C"},
                actual={"index": idx, "title": prop_title, "return_stage": "3C"},
            )
        )
        return

    view_name = str(delta.get("view") or "back").strip().lower()
    if view_name not in {"back", "gameplay"}:
        view_name = "back"
    plan_id_seed = str(state.delta_intents.get("plan_id") or "repair-delta")
    cand_key = _owner.task_preview._candidate_key(
        plan_id_seed,
        view_name,
        "create",
        sorted(prop_flows),
        sorted(genuinely_new_reqs or combined_prop_reqs),
        split_index=idx,
    )
    state.accepted_deltas.append(
        {
            "action": "create",
            "view": view_name,
            "candidate_key": cand_key,
            "candidate_business_id": _owner.task_preview._candidate_business_id(view_name, cand_key),
            "permanent_task_id": None,
            "title": prop_title,
            "flow_ids": sorted(prop_flows),
            "requirement_ids": sorted(combined_prop_reqs),
            "part_kinds": sorted(prop_parts),
            "role": prop_role or "producer",
            "roles": sorted(prop_roles) or ["producer"],
            "responsibilities": prop_resps,
        }
    )
    state.requires_reverification = True


def _discover_semantic_repair_duplicate(
    _owner, state, prop_title, prop_resps, prop_flows, prop_reqs, new_reqs, prop_parts,
    prop_roles, prop_role,
):
    genuinely_new_reqs = new_reqs - state.all_existing_reqs
    combined_prop_reqs = prop_reqs | new_reqs
    cand_title_tokens = _owner._meaningful_tokens(prop_title)
    cand_all_tokens = _owner._meaningful_tokens(prop_title + " " + " ".join(prop_resps))
    dup_match: dict[str, Any] | None = None
    for existing in state.existing_tasks_index:
        existing_reqs = existing["requirement_ids"]
        existing_flows = existing["flow_ids"]
        # 1. Exact/subset obligation overlap with zero genuinely new requirements.
        same_flow_overlap = bool(prop_flows and existing_flows and (prop_flows <= existing_flows))
        covered = bool(
            (combined_prop_reqs and existing_reqs and (combined_prop_reqs <= existing_reqs) and not genuinely_new_reqs)
            or (not genuinely_new_reqs and not combined_prop_reqs and same_flow_overlap)
        )
        same_part_or_role = bool(
            (not prop_parts or not existing["part_kinds"] or prop_parts <= existing["part_kinds"])
            and (not prop_roles or not existing["roles"] or prop_roles <= existing["roles"])
        )
        if covered and same_part_or_role and (same_flow_overlap or (combined_prop_reqs and existing_reqs)):
            dup_match = {
                "existing_task_id": existing["task_id"],
                "reason": "duplicate_flow_requirement_obligation",
                "title": prop_title,
            }
            break
        # 2. Repair-synonym lexical overlap whenever no genuinely new requirement IDs are declared.
        if not genuinely_new_reqs:
            union = cand_title_tokens | existing["title_tokens"]
            inter = cand_title_tokens & existing["title_tokens"]
            jaccard = (len(inter) / len(union)) if union else 0.0
            containment = (len(inter) / len(cand_title_tokens)) if cand_title_tokens else 0.0
            all_inter = cand_all_tokens & existing["tokens"]
            all_contain = (len(all_inter) / len(cand_all_tokens)) if cand_all_tokens else 0.0
            if (_owner._has_repair_hint(prop_title) and (containment >= 0.5 or all_contain >= 0.6)) or jaccard >= 0.65:
                dup_match = {
                    "existing_task_id": existing["task_id"],
                    "reason": "synonymous_repair_task_overlap",
                    "title": prop_title,
                    "overlap": round(max(jaccard, containment, all_contain), 3),
                }
                break
    return genuinely_new_reqs, combined_prop_reqs, dup_match


def _validate_repair_candidate_scope(_owner, state, idx, delta, action, prop_flows):
    if state.known_flows and prop_flows and not delta.get("introduces_3b_flow"):
        unknown_flows = sorted(prop_flows - state.known_flows)
        if unknown_flows:
            state.diagnostics.append(
                _owner._diag(
                    _owner.codec.ReasonCode.MAPPING_MISMATCH,
                    stage=_owner.codec.Stage.REFERENCE,
                    entity_id=state.entity_id,
                    expected={"known_flow_ids": sorted(state.known_flows), "return_stage": "3C"},
                    actual={"unknown_flow_ids": unknown_flows, "return_stage": "3C"},
                )
            )
            return False

    # Block using old done status to cover newly added obligations.
    if delta.get("use_old_done_for_new_obligations") is True or delta.get("skip_reverification") is True:
        state.requires_reverification = True
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected={"old_done_covers_new_obligations": False, "requires_chapter6_reverification": True, "return_stage": "3C"},
                actual={"index": idx, "attempted_old_done_coverage": True, "return_stage": "3C"},
                resume_ref=_owner.task_resolver.TRIPLET["master"],
            )
        )
        return False

    # Reject allocating permanent integer ID inside a create proposal.
    if action == "create" and delta.get("task_id") is not None:
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected={"permanent_task_ids_allocated": False, "use_candidate_key": True, "return_stage": "3C"},
                actual={"index": idx, "supplied_permanent_task_id": delta.get("task_id"), "return_stage": "3C"},
                resume_ref=_owner.task_resolver.TRIPLET["master"],
            )
        )
        return False
    return True
