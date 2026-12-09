"""Task preview preview delta merges."""

from __future__ import annotations


def _append_merge_target_delta(
    _owner, append_delta, existing_task_coverage, f_ids, ledger_blocks, merge_lineage, obl_ids,
    op, part_kinds, plan_id, plan_ref, req_by_id, req_ids, roles, target_tid, view,
):
    if target_tid is not None:
        cov = existing_task_coverage[(view, target_tid)]
        append_delta(
            {
                "action": "merge",
                "task_id": target_tid,
                "candidate_key": None,
                "business_id": cov["business_id"],
                "view": view,
                "plan_ref": _owner.copy.deepcopy(plan_ref),
                "status": cov["status"],
                "preserved_fields": ["taskmaster_id", "business_id", "status", "history"],
                "requirement_ids": req_ids,
                "flow_ids": f_ids,
                "part_kinds": part_kinds,
                "roles": roles,
                "obligation_ids": obl_ids,
                "scope": _owner.copy.deepcopy(op["scope"]),
                "source_diff_evidence": _owner.copy.deepcopy(op["source_diff_evidence"]),
                "lineage": merge_lineage,
                "rationale": op["rationale"],
                "old_done_satisfies_new_obligations": False,
                "requires_new_verification": True,
            }
        )
    else:
        ckey = op.get("candidate_key") or _owner._candidate_key(plan_id, view, "merge", f_ids, req_ids)
        proposed_bid = (
            op.get("proposed_business_id")
            if op.get("proposed_business_id") is not None
            else op.get("business_id")
        )
        append_delta(
            _owner._normalize_create_proposal(
                plan_id=plan_id,
                plan_ref=plan_ref,
                view=view,
                action="merge",
                candidate_key=ckey,
                proposed_business_id=proposed_bid,
                requirement_ids=req_ids,
                flow_ids=f_ids,
                part_kinds=part_kinds,
                roles=roles,
                obligation_ids=obl_ids,
                req_by_id=req_by_id,
                ledger_blocks=ledger_blocks,
                title_override=op.get("title"),
                lineage=merge_lineage,
                scope=op["scope"],
                source_diff_evidence=op["source_diff_evidence"],
                rationale=op["rationale"],
            )
        )


def _record_explicit_merge_delta(
    _owner, op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    existing_task_coverage, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref,
    req_by_id, handled_existing_tasks, impl_def_req_ids, ver_by_id, ledger_blocks, plan_id,
    triplet, absorbed_merge_source_tasks,
):
    src_tids = list(op["source_task_ids"])
    view = op["view"]
    target_tid = op.get("target_task_id")
    view_map = triplet["back_by_tid"] if view == "back" else triplet["gameplay_by_tid"]
    for stid in src_tids:
        handled_existing_tasks.add((view, stid))
        if target_tid is None or stid != target_tid:
            absorbed_merge_source_tasks.add(stid)
    req_ids = sorted(set(op.get("requirement_ids", [])))
    f_ids = sorted(set(op.get("flow_ids", [])))
    obl_ids = sorted(
        set(op.get("obligation_ids", []))
        | {flow_obligation_id[fid] for fid in f_ids}
        | {other_ver_obligation_id[rid] for rid in req_ids if rid in other_ver_obligation_id}
    )
    part_kinds = sorted(
        set(op.get("part_kinds", []))
        | {
            p["kind"]
            for fid in f_ids
            for p in flows_by_id[fid]["parts"]
            if p["applicability"] == "applicable"
        }
    )
    roles = (
        sorted(set(op["roles"]))
        if "roles" in op
        else _owner._infer_roles(
            flow_ids=f_ids,
            requirement_ids=req_ids,
            part_kinds=part_kinds,
            ver_by_id=ver_by_id,
            impl_def_req_ids=impl_def_req_ids,
        )
    )
    covered_reqs.update(req_ids)
    covered_flows.update(f_ids)
    covered_obls.update(obl_ids)
    for fid in f_ids:
        covered_parts_by_flow.setdefault(fid, set()).update(part_kinds)
    merge_lineage = {
        **_owner.copy.deepcopy(op["lineage"]),
        "source_task_ids": src_tids,
        "source_statuses": {str(s): triplet["master"][s].get("status") for s in src_tids},
        "source_business_ids": {str(s): view_map[s]["id"] for s in src_tids},
    }
    _append_merge_target_delta(_owner,
        append_delta, existing_task_coverage, f_ids, ledger_blocks, merge_lineage, obl_ids, op,
        part_kinds, plan_id, plan_ref, req_by_id, req_ids, roles, target_tid, view,
    )
