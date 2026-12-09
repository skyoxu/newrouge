"""Defect routing repair candidate existing."""

from __future__ import annotations


def _accept_existing_repair_delta(
    _owner, state, idx, delta, action, prop_title, prop_resps, prop_flows, prop_reqs, new_reqs,
    prop_parts, prop_roles, prop_role,
):
    target_tid_raw = delta.get("task_id", state.tid)
    try:
        target_tid = int(target_tid_raw)
    except (TypeError, ValueError):
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.INVALID_TYPE,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected="positive integer existing task_id",
                actual=target_tid_raw,
            )
        )
        return
    if target_tid not in state.master_by_id:
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.UNKNOWN_ENTITY,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=str(target_tid),
                expected="existing mature Task in tasks.json",
                actual={"task_id": target_tid, "present": False, "return_stage": "3C"},
                resume_ref=_owner.task_resolver.TRIPLET["master"],
            )
        )
        return
    if delta.get("rewrite_task_id") is True or delta.get("erase_done_history") is True:
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=str(target_tid),
                expected={"preserve_mature_task_id_and_done_history": True, "return_stage": "3C"},
                actual={"rewrite_task_id": bool(delta.get("rewrite_task_id")), "erase_done_history": bool(delta.get("erase_done_history")), "return_stage": "3C"},
                resume_ref=_owner.task_resolver.TRIPLET["master"],
            )
        )
        return
    # Check M:N Flow preservation on existing Task.
    existing_bmeta = state.binding_task_map.get(target_tid, {})
    existing_flows = set(existing_bmeta.get("flow_ids") or set())
    if existing_flows and prop_flows and not existing_flows.issubset(prop_flows) and not delta.get("reviewed_flow_removal"):
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=str(target_tid),
                expected={"preserved_many_to_many_flows": sorted(existing_flows), "return_stage": "3C"},
                actual={"proposed_flows": sorted(prop_flows), "dropped_flows": sorted(existing_flows - prop_flows), "return_stage": "3C"},
            )
        )
        return

    state.affected_task_ids.add(target_tid)
    existing_status = str((state.master_by_id[target_tid]).get("status") or "").strip().lower()
    if action in {"update", "split", "merge", "retire"} and (new_reqs or prop_resps or existing_status == "done" or action == "retire"):
        state.requires_reverification = True
    state.accepted_deltas.append(
        {
            "action": action,
            "task_id": target_tid,
            "preserved_status": existing_status,
            "requires_chapter6_reverification": bool(existing_status == "done" and action != "reuse"),
            "flow_ids": sorted(existing_flows | prop_flows),
            "requirement_ids": sorted(new_reqs | prop_reqs),
            "roles": sorted(prop_roles),
            "responsibilities": prop_resps,
        }
    )
