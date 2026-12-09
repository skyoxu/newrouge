"""Verification scope manifest index."""

from __future__ import annotations

from typing import Any


def _index_scope_plan_definitions(_owner, ctx, index):
    for pid in sorted(ctx.plans):
        doc = ctx.plans[pid]["doc"]
        definitions = doc.get("definitions") if type(doc.get("definitions")) is dict else {}
        index.plan_flows[pid] = []
        for flow in definitions.get("flows") or []:
            if type(flow) is dict and type(flow.get("id")) is str and flow["id"].strip():
                index.plan_flows[pid].append(flow["id"])
                index.plan_flow_owner.setdefault(flow["id"], (pid, flow))
                index.flow_plans.setdefault(flow["id"], set()).add(pid)
        index.plan_requirements[pid] = _owner._strings(item.get("requirement_id") for item in doc.get("requirements") or []
                                                if type(item) is dict)


def _flow_info(_owner, index: _Index, fid: str) -> dict[str, Any]:
    return index.flows.setdefault(fid, {"entries": [], "test_ids": set(), "task_ids": set(), "requirement_ids": set(),
                                        "planned_in": set(), "active_in": set(), "files": set(), "manifests": set()})


def _index_manifests(_owner, ctx: _Ctx, index: _Index) -> None:
    for rel in sorted(ctx.manifests):
        manifest = ctx.manifests[rel]
        doc = manifest["doc"]
        baseline = "baseline" in manifest["roles"]
        local_tests: dict[str, dict] = {}
        for test in doc.get("tests") or []:
            if type(test) is dict and type(test.get("id")) is str and test["id"].strip():
                local_tests[test["id"]] = test
                index.tests.setdefault(test["id"], []).append({"manifest": rel, "doc": test, "baseline": baseline})
        for flow in doc.get("flows") or []:
            if type(flow) is not dict or type(flow.get("id")) is not str or not flow["id"].strip():
                continue
            fid = flow["id"]
            info = _owner._flow_info(index, fid)
            planned = _owner._planned_flow(flow)
            test_ids = _owner.closure._str_ids(flow.get("test_ids"))
            for handoff in flow.get("handoffs") or []:
                if type(handoff) is not dict:
                    continue
                test_ids += [t for t in _owner.closure._str_ids(handoff.get("test_ids")) if t not in test_ids]
                contract = _owner.closure._try_path(handoff.get("contract_ref"))
                if contract:
                    info["files"].add(contract)
            for value in flow.get("source_paths") or []:
                path = _owner.closure._try_path(value)
                if path:
                    info["files"].add(path)
            info["entries"].append({"manifest": rel, "doc": flow, "test_ids": list(test_ids)})
            info["test_ids"].update(test_ids)
            info["task_ids"].update(int(t) for t in _owner.closure._task_ids(flow.get("task_ids")))
            info["requirement_ids"].update(_owner.closure._str_ids(flow.get("requirement_ids")))
            info["manifests"].add(rel)
            if planned:
                info["planned_in"].add(rel)
            for test_id in test_ids:
                index.test_flows.setdefault(test_id, set()).add(fid)
                # Implemented baseline tests are indexed even when the owning Flow was (re)marked planned in place,
                # so an in-place planned reclassification can never hide a cumulative regression.
                if baseline and _owner._impl(local_tests.get(test_id)):
                    index.baseline_impl_tests.add(test_id)
                    if not planned:
                        info["active_in"].add(rel)
    index.baseline_active_flows = {fid for fid, info in index.flows.items() if info["active_in"]}


def _index_records(_owner, ctx: _Ctx, index: _Index) -> None:
    _index_scope_plan_definitions(_owner, ctx, index)
    for pid in sorted(ctx.bindings):
        binding = ctx.bindings[pid]
        doc = binding["doc"]
        flows_here = index.binding_flows_by_plan.setdefault(pid, set())
        for mapping in doc.get("task_mappings") or []:
            if type(mapping) is not dict:
                continue
            tids = _owner.closure._task_ids([mapping.get("task_id")])
            if not tids:
                continue
            tid = int(tids[0])
            for fid in _owner.closure._str_ids(mapping.get("flow_ids")):
                index.mapping_flows_by_task.setdefault(tid, set()).add(fid)
                index.mapping_tasks_by_flow.setdefault(fid, set()).add(tid)
                index.flow_plans.setdefault(fid, set()).add(pid)
                flows_here.add(fid)
            index.mapping_reqs_by_task.setdefault(tid, set()).update(_owner.closure._str_ids(mapping.get("requirement_ids")))
        for item in doc.get("obligations") or []:
            if type(item) is not dict or type(item.get("id")) is not str or not item["id"].strip():
                continue
            meta5 = _owner.closure._tag_payload(item.get("responsibility"), _owner.closure.STAGE5_OBL_PREFIX,
                                         (_owner.closure.STAGE4_OBL_PREFIX,))
            meta4 = _owner.closure._tag_payload(item.get("responsibility"), _owner.closure.STAGE4_OBL_PREFIX,
                                         (_owner.closure.STAGE5_OBL_PREFIX,))
            if meta5.get("__malformed__") or meta4.get("__malformed__"):
                ctx.gap(f"binding_obligation:{pid}:{item['id']}", "malformed_obligation_metadata")
            category = meta5.get("category")
            if category is not None and category not in _owner.TIERS:
                ctx.gap(f"binding_obligation:{pid}:{item['id']}", "unknown_obligation_category")
                category = None
            future_flows = set(_owner.closure._str_ids(meta5.get("out_of_scope_future_flow_ids")))
            flow_ids = list(dict.fromkeys(_owner.closure._str_ids(item.get("flow_ids")) + _owner.closure._meta_ids(meta5, "flow_ids")
                                          + _owner.closure._meta_ids(meta4, "flow_ids")))
            test_ids = list(dict.fromkeys(_owner.closure._str_ids(item.get("test_ids")) + _owner.closure._meta_ids(meta5, "test_ids")
                                          + _owner.closure._meta_ids(meta4, "test_ids")))
            paths: list[str] = []
            refs_valid = True
            for ref in item.get("verification_refs") or []:
                found, valid = _owner.closure._owned_paths(ref)
                paths.extend(found)
                refs_valid = refs_valid and valid
            record = {"plan_id": pid, "id": item["id"], "doc": item, "category": category,
                      "flow_ids": flow_ids, "future_flow_ids": sorted(future_flows), "test_ids": test_ids,
                      "requirement_ids": _owner.closure._str_ids(item.get("requirement_ids")),
                      "verification_paths": sorted(set(paths)), "verification_refs_valid": refs_valid,
                      "binding_revision": binding["binding_revision"],
                      "manual_checks": _owner._strings(_owner._manual_checks(meta5.get("human_verification"))
                                                + _owner._manual_checks(meta4.get("human_verification"))
                                                + _owner._manual_checks(item.get("human_verification")))}
            index.binding_obligations.append(record)
            for fid in flow_ids:
                index.flow_plans.setdefault(fid, set()).add(pid)
                if category != "out_of_scope_future" and fid not in future_flows:
                    flows_here.add(fid)
            for test_id in test_ids:
                owned_manifest_flows = [
                    fid for fid in flow_ids
                    if fid in index.flows and test_id in index.flows[fid]["test_ids"]
                ]
                for fid in flow_ids:
                    if not owned_manifest_flows or fid not in index.flows or fid in owned_manifest_flows:
                        index.test_flows.setdefault(test_id, set()).add(fid)
        for item in doc.get("implementation_objects") or []:
            if type(item) is not dict or type(item.get("id")) is not str or not item["id"].strip():
                continue
            target_paths, target_valid = _owner.closure._owned_paths(item.get("target_ref")) \
                if item.get("target_ref") is not None else ([], False)
            index.impl_objects.append({
                "plan_id": pid, "id": item["id"], "existing": item.get("availability") == "existing",
                "responsible": sorted({int(t) for t in _owner.closure._task_ids(item.get("responsible_task_ids"))}),
                "target_paths": sorted(set(target_paths)), "target_valid": target_valid, "doc": item,
                "binding_revision": binding["binding_revision"]})
