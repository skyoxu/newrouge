"""Formal flow lineage."""

from __future__ import annotations

from typing import Any


def _verify_single_flow_and_stage_obligation_membership(
    _owner, diagnostics, plan_rel, plan_id, b3_rel, cat_doc, plan_doc, b1_doc, active_binding_doc,
):
    flow_defs = ((plan_doc or {}).get("definitions") or {}).get("flows") or [] if isinstance(plan_doc, dict) else []
    cat_flow_owners = [
        r for r in ((cat_doc or {}).get("definition_owners") or [])
        if isinstance(r, dict) and r.get("kind") == "flow" and (r.get("plan_ref") or {}).get("entity_id") == plan_id
    ] if isinstance(cat_doc, dict) else []
    single_flow_preserved = (
        len(flow_defs) == 1
        and flow_defs[0].get("id") == _owner.EXPECTED_FLOW_ID
        and len(cat_flow_owners) == 1
        and cat_flow_owners[0].get("definition_id") == _owner.EXPECTED_FLOW_ID
        and _owner.EXPECTED_LOGICAL_FLOW_KEY in _owner.json.dumps(plan_doc, ensure_ascii=True)
    )
    if not single_flow_preserved:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_id,
            {"single_flow_id": _owner.EXPECTED_FLOW_ID, "logical_flow": _owner.EXPECTED_LOGICAL_FLOW_KEY},
            {"plan_flows": [f.get("id") for f in flow_defs if isinstance(f, dict)], "catalog_flow_owners": cat_flow_owners},
            plan_rel,
        ))

    req_verif = (plan_doc or {}).get("requirement_verification") or [] if isinstance(plan_doc, dict) else []
    route_members = (plan_doc or {}).get("requirement_route_memberships") or [] if isinstance(plan_doc, dict) else []
    plan_reqs = {r.get("requirement_id") for r in req_verif if isinstance(r, dict) and r.get("requirement_id")}
    sinks_present = {r.get("sink_id") for r in req_verif if isinstance(r, dict) and r.get("sink_id")}
    b_Reqs_3c = {
        rid for m in ((b1_doc or {}).get("task_mappings") or []) if isinstance(m, dict) for rid in (m.get("requirement_ids") or [])
    }
    b_Reqs_s5 = {
        rid for m in ((active_binding_doc or {}).get("task_mappings") or []) if isinstance(m, dict) for rid in (m.get("requirement_ids") or [])
    }
    membership_consistent = (
        len(plan_reqs) == 9
        and len(route_members) == 6
        and set(_owner.REQUIRED_NON_TASK_SINKS).issubset(sinks_present)
        and b_Reqs_3c == plan_reqs
        and b_Reqs_s5 == plan_reqs
    )
    if not membership_consistent:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.BUNDLE,
            plan_id,
            {"requirement_count": 9, "route_memberships": 6, "sinks": list(_owner.REQUIRED_NON_TASK_SINKS)},
            {"plan_reqs": len(plan_reqs), "b3c_reqs": len(b_Reqs_3c), "bs5_reqs": len(b_Reqs_s5), "sinks": sorted(sinks_present)},
            b3_rel,
        ))
    return single_flow_preserved, membership_consistent


def _compare_public_origin_and_live_task_assignments(
    _owner, diagnostics, plan_id, root, cat_doc, origins_doc, iset_by_tid,
):
    origin_res_summary: dict[str, _owner.Any] = {}
    applicable_digests: set[str] = set()
    task_index_by_tid = {
        r["task_id"]: r
        for r in ((cat_doc or {}).get("task_index") or [])
        if isinstance(r, dict) and type(r.get("task_id")) is int
    } if isinstance(cat_doc, dict) else {}
    origins_by_tid = {
        r["task_id"]: r
        for r in ((origins_doc or {}).get("tasks") or [])
        if isinstance(r, dict) and type(r.get("task_id")) is int
    } if isinstance(origins_doc, dict) else {}

    origin_parity_ok = True
    for tid in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
        if tid not in task_index_by_tid or tid not in origins_by_tid:
            origin_parity_ok = False
            continue
        if task_index_by_tid[tid].get("plan_refs") != origins_by_tid[tid].get("plan_refs"):
            origin_parity_ok = False
        if task_index_by_tid[tid].get("binding_refs") != origins_by_tid[tid].get("binding_refs"):
            origin_parity_ok = False
        cached_iset = iset_by_tid.get(tid) if isinstance(iset_by_tid, dict) else None
        if isinstance(cached_iset, dict) and cached_iset.get("ok") is True and cached_iset.get("stable") is True:
            res_plan_ids = sorted({
                item["details"]["plan_id"]
                for item in (cached_iset.get("items") or [])
                if isinstance(item, dict)
                and item.get("category") == "plan"
                and isinstance(item.get("details"), dict)
                and type(item["details"].get("plan_id")) is str
            })
            res_ok = True
            res_stable = True
            res_route = cached_iset.get("route")
            app_dg = cached_iset.get("applicable_set_digest")
        else:
            res = _owner.task_resolver.resolve_task_origin(root, tid)
            res_plan_ids = [
                p.get("entity_id")
                for p in (res.get("plan_refs") or [])
                if isinstance(p, dict) and type(p.get("entity_id")) is str
            ]
            res_ok = res.get("ok") is True
            res_stable = res.get("stable") is True
            res_route = res.get("route")
            app_dg = res.get("applicable_set_digest")
        origin_res_summary[str(tid)] = {
            "ok": res_ok,
            "stable": res_stable,
            "route": res_route,
            "applicable_plan_ids": res_plan_ids,
            "applicable_set_digest": app_dg,
        }
        if not (res_ok and res_stable and res_route == "B"):
            origin_parity_ok = False
        if res_plan_ids != [plan_id]:
            origin_parity_ok = False
        if type(app_dg) is str and app_dg.startswith("sha256:"):
            applicable_digests.add(app_dg)
        else:
            origin_parity_ok = False

    if not origin_parity_ok or len(applicable_digests) < 1:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.BUNDLE,
            "task_origin_parity",
            {"tasks": [_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID], "route": "B", "consistent_applicable_set": True},
            {"origin_res": origin_res_summary, "unique_applicable_digests": len(applicable_digests)},
            _owner.ORIGINS_PATH,
        ))
    return origin_res_summary
