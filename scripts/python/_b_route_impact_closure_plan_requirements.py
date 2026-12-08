"""Governed impact closure plan requirements."""

from __future__ import annotations


def _link_plan_requirements(_owner, graph, root, pid, rev, doc, part, auth, plan_key, req):
    identity = doc.get("source_identity") if type(doc.get("source_identity")) is dict else {}
    for field, category in (("manifest_ref", "source_manifest"), ("ledger_ref", "source_ledger")):
        if identity.get(field) is not None:
            _owner._link_owned(graph, root, identity[field], plan_key, f"{category}_ref", auth, part, "3A",
                        category=category)

    for item in doc.get("requirements") or []:
        if type(item) is not dict or type(item.get("requirement_id")) is not str:
            continue
        rid = item["requirement_id"]
        rk = req(rid)
        graph.owner(rk, pid, "requirement", rid, rev)
        graph.nodes[rk]["flags"].add("declared")
        graph.edge(rk, plan_key, "requirement_plan", auth, part)
        for sb in _owner._str_ids(item.get("source_block_ids")):
            graph.edge(graph.node("source_block", sb), rk, "source_block_requirement", auth, part)
        for prior in _owner._str_ids(item.get("prior_requirement_ids")):
            graph.edge(req(prior), rk, "prior_requirement", auth, part)
            graph.topo_edge(req(prior), rk)
        for sink in _owner._str_ids(item.get("non_task_sinks")):
            ov = graph.node("other_verification", sink)
            graph.edge(rk, ov, "requirement_non_task_sink", auth, part)
            graph.nodes[rk]["links"].add(ov)


def _link_plan_definitions(_owner, graph, pid, rev, definitions, part, auth, plan_key, req, flow_ref):
    for field, kind in (("commands", "command"), ("states", "state"), ("rules", "rule")):
        for item in definitions.get(field) or []:
            if type(item) is not dict or type(item.get("id")) is not str:
                continue
            did = item["id"]
            dk = graph.node(kind, f"{pid}:{did}", partition=part, authority=auth)
            graph.owner(dk, pid, kind, did, rev)
            graph.nodes[dk]["flags"].add("defined")
            graph.edge(dk, plan_key, "definition_plan", auth, part)
            for rid in _owner._str_ids(item.get("requirement_ids")):
                graph.edge(dk, req(rid), "definition_requirement", auth, part)
            for use in item.get("uses") or []:
                used = _owner._use_key(graph, use, pid, part, auth)
                if used:
                    graph.edge(used, dk, "definition_use", auth, part)
            for fid in _owner._str_ids(item.get("flow_ids")):
                graph.edge(dk, flow_ref(fid), "definition_flow", auth, part)


def _link_plan_flows(_owner, graph, pid, rev, definitions, part, auth, plan_key, req, flow_ref, req_flow):
    for flow in definitions.get("flows") or []:
        if type(flow) is not dict or type(flow.get("id")) is not str:
            continue
        fid = flow["id"]
        fk = graph.node("flow", fid, partition=part, authority=auth)
        graph.owner(fk, pid, "flow", fid, rev)
        rec = graph.nodes[fk]
        rec["flags"].add("plan_declared")
        if "planned" in (flow.get("availability"), flow.get("status"), flow.get("state")):
            rec["flags"].add("declared_planned")
        graph.edge(fk, plan_key, "flow_plan", auth, part)
        for sb in _owner._str_ids(flow.get("source_block_ids")):
            graph.edge(graph.node("source_block", sb), fk, "source_block_flow", auth, part)
        for rid in _owner._str_ids(flow.get("requirement_ids")):
            req_flow(req(rid), fk, "requirement_flow")
        for cap in _owner._str_ids(flow.get("capability_ids")) + _owner._str_ids(flow.get("capability_refs")):
            graph.edge(graph.node("capability", cap), fk, "capability_flow", auth, part)
        for use in flow.get("state_owners") or []:
            used = _owner._use_key(graph, use, pid, part, auth)
            if used:
                graph.edge(used, fk, "state_owner_flow", auth, part)
        for rule in flow.get("rule_ids") or []:
            used = _owner._use_key(graph, rule, pid, part, auth, default_kind="rule")
            if used:
                graph.edge(used, fk, "rule_flow", auth, part)
        for use in flow.get("rule_uses") or []:
            used = _owner._use_key(graph, use, pid, part, auth, default_kind="rule")
            if used:
                graph.edge(used, fk, "rule_flow", auth, part)
        for block_name in ("ui", "human_verification"):
            block = flow.get(block_name)
            if type(block) is dict:
                used = _owner._use_key(graph, block.get("owner"), pid, part, auth)
                if used and used != fk:
                    graph.edge(used, fk, f"{block_name}_owner_flow", auth, part)
        for item in flow.get("parts") or []:
            if type(item) is dict and item.get("kind") in _owner.PART_KINDS and item.get("applicability") == "applicable":
                pk = graph.node("part", f"{pid}:{fid}:{item['kind']}", partition=part, authority=auth)
                graph.edge(pk, fk, "part_flow", auth, part)
        for handoff in flow.get("handoffs") or []:
            _owner._flow_link(graph, handoff, fid, pid, part, auth, "flow_handoff")
        graph_doc = flow.get("graph") if type(flow.get("graph")) is dict else {}
        for gnode in graph_doc.get("nodes") or []:
            if type(gnode) is not dict:
                continue
            graph.topo.setdefault(_owner._topo_flow_node({"flow_id": fid, "node_id": gnode.get("id")}, fid), set())
            for use in [gnode.get("owner")] + list(gnode.get("command_uses") or []) + list(gnode.get("state_uses") or []):
                used = _owner._use_key(graph, use, pid, part, auth)
                if used and used != fk:
                    graph.edge(used, fk, "graph_node_use", auth, part)
        for gedge in graph_doc.get("edges") or []:
            _owner._flow_link(graph, gedge, fid, pid, part, auth, "flow_graph_edge")
        for loop in graph_doc.get("loops") or []:
            anchors = [a for a in (loop.get("anchors") or []) if type(a) is dict] if type(loop) is dict else []
            nodes = [_owner._topo_flow_node(a, fid) for a in anchors]
            for index, node in enumerate(nodes):
                graph.topo_edge(node, nodes[(index + 1) % len(nodes)])
            for anchor in anchors:
                if type(anchor.get("flow_id")) is str and anchor["flow_id"] != fid:
                    graph.edge(fk, flow_ref(anchor["flow_id"]), "flow_loop", auth, part)
