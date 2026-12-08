"""Task preview preview delta updates."""

from __future__ import annotations


def _record_explicit_reuse_delta(
    _owner, op, append_delta, change_intents, covered_reqs, covered_flows, covered_obls,
    covered_parts_by_flow, existing_task_coverage, flow_obligation_id, flows_by_id,
    other_ver_obligation_id, plan_ref, req_by_id, handled_existing_tasks, triplet,
):
    tid = op["task_id"]
    view = op["view"]
    cov = existing_task_coverage[(view, tid)]
    req_ids = sorted(set(op.get("requirement_ids", cov["requirement_ids"])) & set(req_by_id))
    f_ids = sorted(set(op.get("flow_ids", cov["flow_ids"])) & set(flows_by_id))
    # Old done task cannot claim reuse for a requirement/flow it did not historically cover!
    uncovered_new_reqs = sorted(set(req_ids) - cov["requirement_ids"])
    uncovered_new_flows = sorted(set(f_ids) - cov["flow_ids"])
    if uncovered_new_reqs or uncovered_new_flows:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3C",
            entity_id=str(tid),
            expected="reuse cannot claim old Task covers newly added Requirements/Flows (old done never satisfies new obligations)",
            actual={
                "task_status": cov["status"],
                "uncovered_new_requirements": uncovered_new_reqs,
                "uncovered_new_flows": uncovered_new_flows,
            },
            resume_ref=change_intents["path"],
            path=change_intents["path"],
        )
    obl_ids = sorted(
        set(op.get("obligation_ids", []))
        | {flow_obligation_id[fid] for fid in f_ids}
        | {other_ver_obligation_id[rid] for rid in req_ids if rid in other_ver_obligation_id}
    )
    part_kinds = sorted(
        set(op.get("part_kinds", cov["part_kinds"]))
        | (
            set()
            if cov["explicit_part_kinds"]
            else {
                p["kind"]
                for fid in f_ids
                for p in flows_by_id[fid]["parts"]
                if p["applicability"] == "applicable"
            }
        )
    )
    roles = sorted(set(op.get("roles", cov["roles"])))
    handled_existing_tasks.add((view, tid))
    covered_reqs.update(req_ids)
    covered_flows.update(f_ids)
    covered_obls.update(obl_ids)
    for fid in f_ids:
        covered_parts_by_flow.setdefault(fid, set()).update(part_kinds)
    append_delta(
        {
            "action": "reuse",
            "task_id": tid,
            "candidate_key": None,
            "business_id": cov["business_id"],
            "view": view,
            "plan_ref": _owner.copy.deepcopy(plan_ref),
            "status": cov["status"],
            "preserved_fields": ["taskmaster_id", "business_id", "status", "history"],
            "definition_digest": _owner.codec.canonical_digest(
                _owner.protection.task_definition_projection(
                    triplet["back_by_tid"][tid] if view == "back" else triplet["gameplay_by_tid"][tid]
                )
            ),
            "requirement_ids": req_ids,
            "flow_ids": f_ids,
            "part_kinds": part_kinds,
            "roles": roles,
            "obligation_ids": obl_ids,
            "old_done_satisfies_new_obligations": False,
        }
    )


def _record_explicit_update_delta(
    _owner, op, append_delta, covered_reqs, covered_flows, covered_obls, covered_parts_by_flow,
    existing_task_coverage, flow_obligation_id, flows_by_id, other_ver_obligation_id, plan_ref,
    req_by_id, handled_existing_tasks, impl_def_req_ids, updated_ops_by_tid, ver_by_id,
):
    tid = op["task_id"]
    view = op["view"]
    cov = existing_task_coverage[(view, tid)]
    updated_ops_by_tid[tid] = op
    if "requirement_ids" in op:
        req_ids = sorted(set(op["requirement_ids"]))
    else:
        req_ids = sorted(cov["requirement_ids"] & set(req_by_id))
    if "flow_ids" in op:
        f_ids = sorted(set(op["flow_ids"]))
    else:
        f_ids = sorted(cov["flow_ids"] & set(flows_by_id))
    if "obligation_ids" in op:
        obl_ids = sorted(set(op["obligation_ids"]))
    else:
        obl_ids = sorted(
            {flow_obligation_id[fid] for fid in f_ids}
            | {other_ver_obligation_id[rid] for rid in req_ids if rid in other_ver_obligation_id}
        )
    part_kinds = sorted(
        set(op.get("part_kinds", cov["part_kinds"]))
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
    handled_existing_tasks.add((view, tid))
    covered_reqs.update(req_ids)
    covered_flows.update(f_ids)
    covered_obls.update(obl_ids)
    for fid in f_ids:
        covered_parts_by_flow.setdefault(fid, set()).update(part_kinds)
    append_delta(
        {
            "action": "update",
            "task_id": tid,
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
            "lineage": _owner.copy.deepcopy(op["lineage"]),
            "rationale": op["rationale"],
            "proposed_fields": _owner.copy.deepcopy(op.get("proposed_fields", {})),
            "old_done_satisfies_new_obligations": False,
            "requires_new_verification": True,
        }
    )


def _record_explicit_retire_delta(
    _owner, op, append_delta, existing_task_coverage, handled_existing_tasks, plan_ref,
    retired_existing_tasks,
):
    tid = op["task_id"]
    view = op["view"]
    cov = existing_task_coverage[(view, tid)]
    handled_existing_tasks.add((view, tid))
    retired_existing_tasks.add(tid)
    append_delta(
        {
            "action": "retire",
            "task_id": tid,
            "candidate_key": None,
            "business_id": cov["business_id"],
            "view": view,
            "plan_ref": _owner.copy.deepcopy(plan_ref),
            "status": cov["status"],
            "preserved_fields": ["taskmaster_id", "business_id", "status", "history"],
            "scope": _owner.copy.deepcopy(op["scope"]),
            "source_diff_evidence": _owner.copy.deepcopy(op["source_diff_evidence"]),
            "lineage": _owner.copy.deepcopy(op["lineage"]),
            "rationale": op["rationale"],
            "authority_ref": op.get("authority_ref"),
        }
    )
