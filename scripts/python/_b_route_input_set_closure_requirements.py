"""Input set closure requirements."""

from __future__ import annotations

from typing import Any


def _observe_requirement_disposition(
    _owner,
    target_plan_ref,
    target_plan_doc,
    req_id,
    _plan_index,
    applicable_req_ids,
    entity_id,
    _validate_flow_owner,
    applicable_flow_ids,
    seen_dispositions,
    dispositions,
):
    t_plan_id = target_plan_doc["plan_id"]
    t_plan_rev = target_plan_doc["revision"]
    idx = _plan_index(target_plan_ref, target_plan_doc)
    applicable_req_ids.add(req_id)
    if req_id not in idx["req_defs"] or req_id not in idx["verif_map"]:
        _owner._fail(
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="committed requirement and requirement_verification disposition",
            actual={"plan_id": t_plan_id, "requirement_id": req_id},
            resume_ref=target_plan_ref["path"],
        )
    verif = idx["verif_map"][req_id]
    disp = verif["disposition"]
    if disp == "source_gap":
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="resolved disposition (flow|other_verification|deferred); source_gap blocks execution",
            actual={"plan_id": t_plan_id, "requirement_id": req_id, "disposition": disp},
            resume_ref=target_plan_ref["path"],
        )
    if disp == "flow":
        fid = verif["flow_id"]
        _validate_flow_owner(fid, resume_ref=target_plan_ref["path"])
        applicable_flow_ids.add(fid)
    for route_fid in idx["route_memberships_by_req"].get(req_id, []):
        _validate_flow_owner(route_fid, resume_ref=target_plan_ref["path"])
        applicable_flow_ids.add(route_fid)
    disp_key = (t_plan_id, t_plan_rev, req_id)
    if disp_key not in seen_dispositions:
        seen_dispositions.add(disp_key)
        dispositions.append(
            {
                "plan_id": t_plan_id,
                "plan_revision": t_plan_rev,
                "requirement_id": req_id,
                "disposition": disp,
                "flow_id": verif["flow_id"],
                "rationale": verif["rationale"],
                "sink_id": verif["sink_id"],
                "verification_ref": verif["verification_ref"],
                "authority_ref": verif["authority_ref"],
                "evidence_ids": sorted(verif["evidence_ids"]),
                "route_flow_ids": sorted(set(idx["route_memberships_by_req"].get(req_id, []))),
            }
        )


def _observe_binding_requirements(
    _owner,
    effective_bindings,
    _load_plan,
    task_binding_entries,
    task_id,
    entity_id,
    _validate_flow_owner,
    applicable_flow_ids,
    _validate_req,
):
    direct_plan_refs: list[dict[str, Any]] = []
    for pid in sorted(effective_bindings):
        bref, _braw, bdoc, mapping, _is_comm = effective_bindings[pid]
        plan_ref = bdoc["plan_ref"]
        direct_plan_refs.append(plan_ref)
        plan_doc = _load_plan(plan_ref)
        plan_id = plan_doc["plan_id"]
        plan_rev = plan_doc["revision"]
        task_binding_entries.append(mapping)

        obl_map = {row["id"]: row for row in bdoc["obligations"]}
        mapped_reqs = list(mapping["requirement_ids"])
        mapped_flows = list(mapping["flow_ids"])
        for obl_id in mapping["obligation_ids"]:
            obl = obl_map[obl_id]
            task_binding_entries.append(obl)
            for req_id in obl["requirement_ids"]:
                if req_id not in mapped_reqs:
                    mapped_reqs.append(req_id)
            for flow_id in obl["flow_ids"]:
                if flow_id not in mapped_flows:
                    mapped_flows.append(flow_id)
        for obj in bdoc["implementation_objects"]:
            if task_id in obj["responsible_task_ids"]:
                task_binding_entries.append(obj)

        if not mapped_reqs and not mapped_flows and "integration_only_owner" not in mapping["roles"]:
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="committed plan requirement disposition or flow definition",
                actual={"binding_path": bref["path"], "requirement_ids": mapped_reqs, "flow_ids": mapped_flows},
                resume_ref=bref["path"],
            )

        cross_plan_reqs: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        for flow_id in mapped_flows:
            owner, owner_plan, flow_def = _validate_flow_owner(flow_id, resume_ref=bref["path"])
            applicable_flow_ids.add(flow_id)
            for freq_id in flow_def.get("requirement_ids", []):
                if owner_plan["plan_id"] == plan_id and owner_plan["revision"] == plan_rev:
                    if freq_id not in mapped_reqs:
                        mapped_reqs.append(freq_id)
                else:
                    cross_plan_reqs.append((owner["plan_ref"], owner_plan, freq_id))
        for req_id in mapped_reqs:
            _validate_req(plan_ref, plan_doc, req_id)
        for owner_pref, owner_pdoc, freq_id in cross_plan_reqs:
            _validate_req(owner_pref, owner_pdoc, freq_id)
    return direct_plan_refs
