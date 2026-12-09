"""Stage5 obligations plan requirements."""

from __future__ import annotations


def _collect_requirement_mappings(_owner, plan, plan_id, plan_ref, prior_binding):
    plan_reqs_by_id = {r["requirement_id"]: r for r in plan["requirements"]}
    plan_verif_by_req = {r["requirement_id"]: r for r in plan["requirement_verification"]}
    plan_app_by_req = {r["requirement_id"]: r for r in plan["applicability"]}
    plan_ev_refs = {(r["owner"], r["ref"]): r for r in plan["evidence_source_refs"]}
    plan_routes_by_req: dict[str, set[str]] = {}
    for row in plan["requirement_route_memberships"]:
        plan_routes_by_req.setdefault(row["requirement_id"], set()).add(row["flow_id"])

    mapped_req_ids: set[str] = set()
    for m in prior_binding["task_mappings"]:
        mapped_req_ids.update(m["requirement_ids"])
    for rid in sorted(mapped_req_ids | set(plan_verif_by_req)):
        vrow = plan_verif_by_req.get(rid)
        if vrow is not None and vrow["disposition"] == "source_gap":
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                "resolved 3A/3B requirement disposition (source_gap blocks Stage-5 binding)",
                {"plan_id": plan_id, "requirement_id": rid, "disposition": "source_gap"},
                entity_id=rid,
                resume_ref=plan_ref["path"],
                return_stage="3A",
            )
    return mapped_req_ids, plan_app_by_req, plan_ev_refs, plan_reqs_by_id, plan_verif_by_req
