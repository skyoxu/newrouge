"""Task preview preview auto reuse."""

from __future__ import annotations


def _append_covered_reuse_delta(
    _owner, matched_reqs, matched_flows, matched_flow_obls, other_ver_obligation_id, cov,
    inferred_parts, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    handled_existing_tasks, view_name, tid, append_delta, plan_ref, triplet,
):
    matched_obls = sorted(
        matched_flow_obls
        | {other_ver_obligation_id[rid] for rid in matched_reqs if rid in other_ver_obligation_id}
    )
    matched_parts = sorted(cov["part_kinds"] | inferred_parts)
    roles = sorted(cov["roles"])
    covered_reqs.update(matched_reqs)
    covered_flows.update(matched_flows)
    covered_obls.update(matched_obls)
    for fid in matched_flows:
        covered_parts_by_flow.setdefault(fid, set()).update(matched_parts)
    handled_existing_tasks.add((view_name, tid))
    append_delta(
        {
            "action": "reuse",
            "task_id": tid,
            "candidate_key": None,
            "business_id": cov["business_id"],
            "view": view_name,
            "plan_ref": _owner.copy.deepcopy(plan_ref),
            "status": cov["status"],
            "preserved_fields": ["taskmaster_id", "business_id", "status", "history"],
            "definition_digest": _owner.codec.canonical_digest(
                _owner.protection.task_definition_projection(
                    triplet["back_by_tid"][tid] if view_name == "back" else triplet["gameplay_by_tid"][tid]
                )
            ),
            "requirement_ids": matched_reqs,
            "flow_ids": matched_flows,
            "part_kinds": matched_parts,
            "roles": roles,
            "obligation_ids": matched_obls,
            "old_done_satisfies_new_obligations": False,
        }
    )


def _record_implied_reuse_deltas(
    _owner, append_delta, existing_task_coverage, covered_reqs, covered_flows, covered_obls,
    covered_parts_by_flow, handled_existing_tasks, flow_obligation_id, flow_plan_reqs_map,
    flows_by_id, other_ver_obligation_id, plan_ref, retired_existing_tasks, triplet, ver_by_id,
):
    for (view_name, tid), cov in sorted(existing_task_coverage.items()):
        if (view_name, tid) in handled_existing_tasks or tid in retired_existing_tasks:
            continue
        matched_reqs = sorted(
            cov["requirement_ids"] & {rid for rid, v in ver_by_id.items() if v["disposition"] != "deferred"}
        )
        candidate_flows = sorted(cov["flow_ids"] & set(flows_by_id))
        matched_flows: list[str] = []
        matched_flow_obls: set[str] = set()
        inferred_parts: set[str] = set()
        for fid in candidate_flows:
            flow = flows_by_id[fid]
            f_reqs = set(flow_plan_reqs_map[fid])
            f_app_parts = {p["kind"] for p in flow["parts"] if p["applicability"] == "applicable"}
            if cov["status"] == "done":
                reqs_ok = bool(f_reqs) and (f_reqs <= cov["requirement_ids"])
                parts_ok = (not cov["explicit_part_kinds"]) or (f_app_parts <= cov["part_kinds"])
                if reqs_ok and parts_ok:
                    matched_flows.append(fid)
                    matched_flow_obls.add(flow_obligation_id[fid])
                    if not cov["explicit_part_kinds"]:
                        inferred_parts.update(f_app_parts)
                # Else: old done task does NOT satisfy newly introduced Requirements/parts of fid!
            else:
                if cov["has_binding"]:
                    matched_flows.append(fid)
                    if flow_obligation_id[fid] in cov["obligation_ids"]:
                        matched_flow_obls.add(flow_obligation_id[fid])
                elif bool(f_reqs) and (f_reqs <= cov["requirement_ids"]):
                    matched_flows.append(fid)
                    matched_flow_obls.add(flow_obligation_id[fid])
                    if not cov["explicit_part_kinds"]:
                        inferred_parts.update(f_app_parts)
        if not matched_reqs and not matched_flows:
            continue
        _append_covered_reuse_delta(_owner,
            matched_reqs, matched_flows, matched_flow_obls, other_ver_obligation_id, cov, inferred_parts,
            covered_reqs, covered_flows, covered_obls, covered_parts_by_flow, handled_existing_tasks,
            view_name, tid, append_delta, plan_ref, triplet,
        )
