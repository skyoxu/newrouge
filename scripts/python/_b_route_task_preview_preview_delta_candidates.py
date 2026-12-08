"""Task preview preview delta candidates."""

from __future__ import annotations


def _record_explicit_create_delta(
    _owner, op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id,
    impl_def_req_ids, ledger_blocks, plan_id, ver_by_id,
):
    view = op["view"]
    req_ids = sorted(set(op.get("requirement_ids", [])))
    f_ids = sorted(set(op.get("flow_ids", [])))
    ckey = op.get("candidate_key") or _owner._candidate_key(plan_id, view, "create", f_ids, req_ids)
    proposed_bid = (
        op.get("proposed_business_id")
        if op.get("proposed_business_id") is not None
        else op.get("business_id")
    )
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
    append_delta(
        _owner._normalize_create_proposal(
            plan_id=plan_id,
            plan_ref=plan_ref,
            view=view,
            action="create",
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
            rationale=op.get("rationale"),
            proposed_fields=op.get("proposed_fields"),
        )
    )


def _record_split_target_deltas(
    _owner, op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id,
    impl_def_req_ids, ledger_blocks, plan_id, ver_by_id, src_tid, view, triplet,
):
    for s_idx, target in enumerate(op["targets"], start=1):
        t_view = target.get("view", view)
        req_ids = sorted(set(target.get("requirement_ids", [])))
        f_ids = sorted(set(target.get("flow_ids", [])))
        ckey = target.get("candidate_key") or _owner._candidate_key(
            plan_id, t_view, "split", f_ids, req_ids, split_index=s_idx
        )
        proposed_bid = (
            target.get("proposed_business_id")
            if target.get("proposed_business_id") is not None
            else target.get("business_id")
        )
        obl_ids = sorted(
            set(target.get("obligation_ids", []))
            | {flow_obligation_id[fid] for fid in f_ids}
            | {other_ver_obligation_id[rid] for rid in req_ids if rid in other_ver_obligation_id}
        )
        part_kinds = sorted(
            set(target.get("part_kinds", []))
            | {
                p["kind"]
                for fid in f_ids
                for p in flows_by_id[fid]["parts"]
                if p["applicability"] == "applicable"
            }
        )
        roles = (
            sorted(set(target["roles"]))
            if "roles" in target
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
        append_delta(
            _owner._normalize_create_proposal(
                plan_id=plan_id,
                plan_ref=plan_ref,
                view=t_view,
                action="split",
                candidate_key=ckey,
                proposed_business_id=proposed_bid,
                requirement_ids=req_ids,
                flow_ids=f_ids,
                part_kinds=part_kinds,
                roles=roles,
                obligation_ids=obl_ids,
                req_by_id=req_by_id,
                ledger_blocks=ledger_blocks,
                title_override=target.get("title"),
                split_index=s_idx,
                lineage={
                    **_owner.copy.deepcopy(op["lineage"]),
                    "source_task_id": src_tid,
                    "source_status": triplet["master"][src_tid].get("status"),
                },
                scope=op["scope"],
                source_diff_evidence=op["source_diff_evidence"],
                rationale=op["rationale"],
            )
        )


def _record_explicit_split_deltas(
    _owner, op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id,
    impl_def_req_ids, ledger_blocks, plan_id, ver_by_id, handled_existing_tasks,
    split_source_tasks, triplet,
):
    src_tid = op["source_task_id"]
    view = op["view"]
    handled_existing_tasks.add((view, src_tid))
    split_source_tasks.add(src_tid)
    _record_split_target_deltas(_owner,
        op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref, req_by_id, impl_def_req_ids, ledger_blocks, plan_id, ver_by_id, src_tid, view, triplet,
    )
