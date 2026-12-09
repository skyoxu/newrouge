"""Knowledge projection committed plan nodes."""

from __future__ import annotations


def _project_committed_plan_nodes(
    _owner, ctx, chain, stale_plans, add, edge, edges, requirement_tasks, task_index,
    flow_bindings, flow_tasks,
):
    for path, info in sorted(chain["plans"].items()):
        plan = info["plan"]
        plan_id = _owner._id(plan.get("plan_id")) or path
        subject = {"kind": "plan", "id": plan_id}
        source_identity = plan.get("source_identity") if isinstance(plan.get("source_identity"), dict) else {}
        owned = [source_identity.get("manifest_ref"), source_identity.get("ledger_ref")]
        owned += _owner._as_list(plan.get("adoption_proof_refs")) + _owner._as_list(plan.get("evidence_source_refs"))
        fresh = _owner._check_freshness(
            ctx, owned, plan_id, path, subject,
            sealed_logs=_owner._sealed_log_digests(ctx, path, info.get("receipts") or info.get("receipt")),
        ) and plan_id not in stale_plans
        blocked = bool(info.get("scope_blocked"))
        for ref in owned:
            for item in _owner._owned_files(ref):
                src = add(_owner._node("source", item["path"], source_path=item["path"], original_locator=path,
                                implementation_state="not_applicable_non_flow",
                                planning_state="stale" if not fresh else "legacy_unmapped"))
                if src["planning_state"] != "stale" and fresh:
                    src["planning_state"] = "3b_adopted_awaiting_3c"
                src.setdefault("plan_id", plan_id)
        verification = {_owner._id(row.get("requirement_id")): row for row in _owner._as_list(plan.get("requirement_verification"))
                        if isinstance(row, dict) and _owner._id(row.get("requirement_id")) is not None}
        applicability = {_owner._id(row.get("requirement_id")): row for row in _owner._as_list(plan.get("applicability"))
                         if isinstance(row, dict) and _owner._id(row.get("requirement_id")) is not None}
        _project_committed_plan_requirements(_owner,
            ctx, plan, plan_id, info, path, verification, applicability, requirement_tasks, task_index, fresh, blocked, add, edge,
        )
        _project_committed_plan_definitions(_owner,
            plan, plan_id, info, path, fresh, blocked, flow_bindings, flow_tasks, task_index, add, edge, edges,
        )


def _project_committed_plan_requirements(
    _owner, ctx, plan, plan_id, info, path, verification, applicability, requirement_tasks,
    task_index, fresh, blocked, add, edge,
):
    for row in _owner._as_list(plan.get("requirements")):
        rid = _owner._id(row.get("requirement_id")) if isinstance(row, dict) else None
        if rid is None:
            continue
        node = add(_owner._node("requirement", rid))
        node.update(original_locator=f"{path}#/requirements/{rid}", plan_id=plan_id,
                    acceptance_intent=row.get("acceptance_intent"), scope_id=info["scope_id"])
        for block_id in _owner._ids(row.get("source_block_ids")):
            edge(("source", block_id), ("requirement", rid), "projects_to")
        ver = verification.get(rid, {})
        app = applicability.get(rid, {})
        disposition = str(ver.get("disposition") or app.get("disposition") or "")
        other_refs = [ref for ref in _owner._as_list(app.get("other_verification_refs")) if isinstance(ref, dict)]
        sinks = _owner._ids(row.get("non_task_sinks"))
        if disposition in _owner.UNRESOLVED_DISPOSITIONS or (not disposition and not other_refs and not sinks
                                                      and not app.get("non_flow_reason")
                                                      and rid not in requirement_tasks
                                                      and not _owner._flow_for(plan, rid)):
            entry = ctx.issue("blocked", _owner.codec.ReasonCode.UNRESOLVED_REFERENCE, _owner.codec.Stage.REFERENCE, rid,
                              "resolved Flow or legal non-Flow verification destination",
                              disposition or "unresolved", f"{path}#/requirement_verification/{rid}",
                              subject={"kind": "requirement", "id": rid})
            node.update(planning_state="blocked", implementation_state="no_task_yet",
                        verification_destination={"disposition": disposition or "unresolved",
                                                  "rationale": ver.get("rationale") or app.get("rationale")},
                        task_readiness_blocking=False)
            node["diagnostics"].append(entry["diagnostic"])
            continue
        non_flow = (disposition in _owner.NON_FLOW_DISPOSITIONS or bool(app.get("non_flow_reason"))
                    or (disposition != "flow" and (other_refs or sinks)))
        if non_flow:
            destination = {
                "disposition": disposition or "non_flow",
                "other_verification_refs": [ref.get("ref") for ref in other_refs],
                "sink_id": ver.get("sink_id"), "verification_ref": ver.get("verification_ref"),
                "authority_ref": ver.get("authority_ref"), "non_task_sinks": sinks,
                "non_flow_reason": app.get("non_flow_reason") or ver.get("rationale") or app.get("rationale"),
            }
            node.update(planning_state="non_flow_governed", implementation_state="not_applicable_non_flow",
                        verification_destination=destination, task_readiness_blocking=False)
            four = add(_owner._node("four_part", f"requirement:{rid}", plan_id=plan_id,
                             original_locator=f"{path}#/requirement_verification/{rid}",
                             planning_state="non_flow_governed",
                             implementation_state="not_applicable_non_flow",
                             logical_four_part={
                                 "state_change": "not_applicable_non_flow",
                                 "action_or_handoff": "not_applicable_non_flow",
                                 "user_visible_feedback": "not_applicable_non_flow",
                                 "verification_entry": destination,
                             }, verification_destination=destination, task_readiness_blocking=False))
            edge(("requirement", rid), ("four_part", four["id"]), "governed_by")
            if other_refs:
                add(_owner._node("obligation", f"other:{rid}", obligation_class="other_verification",
                          planning_state="non_flow_governed", implementation_state="not_applicable_non_flow",
                          verification_refs=destination["other_verification_refs"], plan_id=plan_id,
                          requirement_ids=[rid], original_locator=f"{path}#/applicability/{rid}"))
                edge(("four_part", four["id"]), ("obligation", f"other:{rid}"), "verified_by")
        else:
            tasks_for = sorted(requirement_tasks.get(rid, set()))
            node["implementation_state"] = _owner._aggregate_implementation(
                [task_index[t]["node"]["implementation_state"] for t in tasks_for if t in task_index])
            node["planning_state"] = "3b_adopted_awaiting_3c" if not tasks_for else "3c_compiled"
            node["verification_destination"] = ({"flow_id": ver.get("flow_id")} if ver.get("flow_id")
                                                else "awaiting_3c_task_compilation")
        if not fresh:
            node["planning_state"] = "stale"
        if blocked:
            node["planning_state"] = "blocked"


def _project_committed_plan_definitions(
    _owner, plan, plan_id, info, path, fresh, blocked, flow_bindings, flow_tasks, task_index, add,
    edge, edges,
):
    definitions = plan.get("definitions") if isinstance(plan.get("definitions"), dict) else {}
    for cap in _owner._as_list(definitions.get("capabilities")):
        cid = (_owner._id(cap.get("capability_id")) or _owner._id(cap.get("id"))) if isinstance(cap, dict) else None
        if cid is None:
            continue
        cnode = add(_owner._node("capability", cid, title=cap.get("title")))
        cnode.update(plan_id=plan_id, original_locator=f"{path}#/definitions/capabilities/{cid}",
                     planning_state="3b_adopted_awaiting_3c" if fresh else "stale")
        for rid in _owner._ids(cap.get("requirement_ids")):
            edge(("requirement", rid), ("capability", cid), "grouped_by")
    for flow in _owner._as_list(definitions.get("flows")):
        fid = _owner._id(flow.get("id")) if isinstance(flow, dict) else None
        if fid is None:
            continue
        stages = flow_bindings.get(fid, set())
        tasks_for = sorted(flow_tasks.get(fid, set()))
        fnode = add(_owner._node("flow", fid))
        fnode.update(plan_id=plan_id, scope_id=info["scope_id"], original_locator=f"{path}#/definitions/flows/{fid}",
                     requirement_ids=_owner._ids(flow.get("requirement_ids")), task_ids=tasks_for,
                     task_readiness_blocking=False, source="b_route_plan")
        bound = _owner._binding_planning_state(stages)
        if bound:
            fnode["planning_state"] = bound
            fnode["implementation_state"] = _owner._aggregate_implementation(
                [task_index[t]["node"]["implementation_state"] for t in tasks_for if t in task_index])
            fnode["verification_destination"] = {"verification_targets": _owner._as_list(flow.get("verification_targets"))}
        else:
            fnode.update(planning_state="3b_adopted_awaiting_3c", implementation_state="no_task_yet",
                         verification_destination="awaiting_3c_task_compilation")
        if not fresh:
            fnode["planning_state"] = "stale"
        if blocked:
            fnode["planning_state"] = "blocked"
        for rid in _owner._ids(flow.get("requirement_ids")):
            edge(("requirement", rid), ("flow", fid), "realized_by")
            for cap_edge in [e for e in edges if e["from"] == f"requirement:{rid}" and e["relation"] == "grouped_by"]:
                edges.append({"from": cap_edge["to"], "to": f"flow:{fid}", "relation": "delivered_by"})
        four = add(_owner._node("four_part", f"flow:{fid}", plan_id=plan_id,
                         original_locator=f"{path}#/definitions/flows/{fid}",
                         logical_four_part=_owner._logical_four_part(flow),
                         implementation_parts=[part.get("kind") for part in _owner._as_list(flow.get("parts"))
                                               if isinstance(part, dict)],
                         planning_state=fnode["planning_state"],
                         implementation_state=fnode["implementation_state"],
                         verification_destination=fnode.get("verification_destination"),
                         task_readiness_blocking=False))
        edge(("flow", fid), ("four_part", four["id"]), "defined_by")
        for tid in tasks_for:
            edge(("four_part", four["id"]), ("task", tid), "compiled_to")
