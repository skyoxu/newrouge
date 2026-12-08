"""Task preview preview gap candidates."""

from __future__ import annotations

from typing import Any


def _propose_flow_gap_deltas(
    _owner, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    flow_obligation_id, flow_plan_reqs_map, flows_by_id, ledger_blocks, plan_id, plan_ref,
    req_by_id, unique_auto_candidate,
):
    real_gaps: list[dict[str, Any]] = []
    for fid in sorted(flows_by_id):
        flow = flows_by_id[fid]
        flow_reqs = flow_plan_reqs_map[fid]
        if not flow_reqs:
            continue
        uncovered_f_reqs = [rid for rid in flow_reqs if rid not in covered_reqs]
        obl_id = flow_obligation_id[fid]
        applicable_parts = sorted(p["kind"] for p in flow["parts"] if p["applicability"] == "applicable")
        uncovered_parts = [pk for pk in applicable_parts if pk not in covered_parts_by_flow.get(fid, set())]
        if fid in covered_flows and not uncovered_f_reqs and obl_id in covered_obls:
            continue
        gap_reqs = uncovered_f_reqs or flow_reqs
        gap_parts = uncovered_parts or applicable_parts
        view = _owner._choose_view_for_flow(flow, flow["parts"])
        ckey, proposed_bid = unique_auto_candidate(view, [fid], gap_reqs)
        proposal = _owner._normalize_create_proposal(
            plan_id=plan_id,
            plan_ref=plan_ref,
            view=view,
            action="create",
            candidate_key=ckey,
            proposed_business_id=proposed_bid,
            requirement_ids=gap_reqs,
            flow_ids=[fid],
            part_kinds=gap_parts,
            roles=["producer"],
            obligation_ids=[obl_id],
            req_by_id=req_by_id,
            ledger_blocks=ledger_blocks,
            rationale=f"Real implementation gap for committed Flow {fid} (requirements: {', '.join(gap_reqs)}).",
        )
        append_delta(proposal)
        covered_flows.add(fid)
        covered_reqs.update(gap_reqs)
        covered_obls.add(obl_id)
        covered_parts_by_flow.setdefault(fid, set()).update(gap_parts)
        real_gaps.append(
            {
                "gap_kind": "flow",
                "flow_id": fid,
                "requirement_ids": gap_reqs,
                "obligation_ids": [obl_id],
                "candidate_key": ckey,
                "view": view,
                "mechanical_four_split": False,
            }
        )
    return real_gaps


def _propose_nonflow_gap_deltas(
    _owner, append_delta, covered_obls, covered_reqs, ledger_blocks, other_verification_items,
    plan_id, plan_ref, real_gaps, req_by_id, unique_auto_candidate,
):
    for item in other_verification_items:
        rid = item["requirement_id"]
        obl_id = item["obligation_id"]
        if rid in covered_reqs and obl_id in covered_obls:
            continue
        view = "back"
        ckey, proposed_bid = unique_auto_candidate(view, [], [rid])
        proposal = _owner._normalize_create_proposal(
            plan_id=plan_id,
            plan_ref=plan_ref,
            view=view,
            action="create",
            candidate_key=ckey,
            proposed_business_id=proposed_bid,
            requirement_ids=[rid],
            flow_ids=[],
            part_kinds=[],
            roles=["integration_only_owner"],
            obligation_ids=[obl_id],
            req_by_id=req_by_id,
            ledger_blocks=ledger_blocks,
            rationale=f"Real non-Flow verification gap for Requirement {rid} (sink: {item['sink_id']}); no Flow fabricated.",
        )
        append_delta(proposal)
        covered_reqs.add(rid)
        covered_obls.add(obl_id)
        real_gaps.append(
            {
                "gap_kind": "other_verification",
                "flow_id": None,
                "requirement_ids": [rid],
                "obligation_ids": [obl_id],
                "candidate_key": ckey,
                "view": view,
                "fabricated_flow": False,
            }
        )


def _fill_preview_implementation_gaps(
    _owner, plan_id, flow_obligation_id, flow_plan_reqs_map, flows_by_id, ledger_blocks, plan_ref,
    req_by_id, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    used_candidate_keys, used_business_ids, append_delta, other_verification_items,
):
    def unique_auto_candidate(view_name: str, f_ids: list[str], req_ids: list[str]) -> tuple[str, str]:
        idx = 0
        while True:
            ckey = _owner._candidate_key(plan_id, view_name, "create", f_ids, req_ids, split_index=idx)
            bid = _owner._candidate_business_id(view_name, ckey)
            if ckey not in used_candidate_keys and bid not in used_business_ids:
                used_candidate_keys.add(ckey)
                used_business_ids.add(bid)
                return ckey, bid
            idx += 1

    # 5. Compute real gaps: uncovered Flows (kept coherent, NEVER mechanically 4-split per part!)
    real_gaps = _propose_flow_gap_deltas(_owner,
        append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
        flow_obligation_id, flow_plan_reqs_map, flows_by_id, ledger_blocks, plan_id, plan_ref, req_by_id, unique_auto_candidate,
    )
    _propose_nonflow_gap_deltas(_owner,
        append_delta, covered_obls, covered_reqs, ledger_blocks, other_verification_items,
        plan_id, plan_ref, real_gaps, req_by_id, unique_auto_candidate,
    )
    return real_gaps
