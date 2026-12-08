"""Governed impact closure plan verification."""

from __future__ import annotations


def _link_plan_verification(_owner, graph, root, pid, doc, part, auth, plan_key, req, flow_ref, req_flow):
    for use in doc.get("logical_references") or []:
        used = _owner._use_key(graph, use, pid, part, auth)
        if used:
            graph.edge(used, plan_key, "logical_reference_plan", auth, part)

    for item in doc.get("requirement_route_memberships") or []:
        if type(item) is dict and type(item.get("requirement_id")) is str and type(item.get("flow_id")) is str:
            req_flow(req(item["requirement_id"]), flow_ref(item["flow_id"]), "requirement_route_flow")

    for item in doc.get("requirement_verification") or []:
        if type(item) is not dict or type(item.get("requirement_id")) is not str:
            continue
        rk = req(item["requirement_id"])
        disposition = item.get("disposition")
        if disposition == "flow" and type(item.get("flow_id")) is str and item["flow_id"].strip():
            req_flow(rk, flow_ref(item["flow_id"]), "requirement_verification_flow")
        elif disposition == "other_verification":
            ident = item.get("verification_ref") or item.get("sink_id")
            if type(ident) is not str or not ident.strip():
                graph.gap(rk, "unresolved_other_verification", "5", auth, part, trigger="always")
                continue
            ov = graph.node("other_verification", ident, partition=part, authority=auth)
            graph.edge(rk, ov, "requirement_verification_sink", auth, part)
            graph.nodes[rk]["links"].add(ov)
            path = _owner._try_path(ident) if "/" in ident else None
            if path:
                graph.edge(graph.path_node(path, category="other_verification"), ov, "path_other_verification",
                           auth, part)
                if _owner._file_exists(root, path):
                    graph.nodes[ov]["flags"].add("files_exist")
                else:
                    graph.gap(ov, "unresolved_other_verification", "5", auth, part, trigger="always")
        elif disposition == "source_gap":
            graph.gap(rk, "requirement_source_gap", "3A", auth, part)

    for item in doc.get("applicability") or []:
        if type(item) is not dict or type(item.get("requirement_id")) is not str:
            continue
        rk = req(item["requirement_id"])
        if item.get("disposition") == "source_gap":
            graph.gap(rk, "requirement_source_gap", "3A", auth, part)
        for ref in item.get("other_verification_refs") or []:
            ov = _owner._other_verification(graph, root, ref, part, auth)
            if ov:
                graph.edge(rk, ov, "requirement_other_verification", auth, part)
                graph.nodes[rk]["links"].add(ov)
            else:
                graph.gap(rk, "unresolved_other_verification_ref", "5", auth, part, trigger="always")


def _link_plan_evidence(_owner, graph, root, doc, part, auth, plan_key, req, flow_ref, req_flow):
    evidence_files: dict[str, list[str]] = {}
    for ref in doc.get("evidence_source_refs") or []:
        if type(ref) is not dict or type(ref.get("ref")) is not str:
            graph.gap(plan_key, "unresolved_evidence_source_ref", "3B", auth, part, trigger="always")
            continue
        paths, _exists = _owner._link_owned(graph, root, ref, plan_key, "evidence_source_ref", auth, part, "3B")
        evidence_files.setdefault(ref["ref"], []).extend(paths)
    for item in doc.get("requirement_evidence") or []:
        if type(item) is not dict or type(item.get("requirement_id")) is not str:
            continue
        rk = req(item["requirement_id"])
        source_ref = item.get("source_ref")
        linked = list(_owner._walk_paths(item)) + (evidence_files.get(source_ref, []) if type(source_ref) is str else [])
        for path in linked:
            graph.edge(graph.path_node(path), rk, "requirement_evidence_path", auth, part)
        for fid in _owner._str_ids(item.get("flow_ids")):
            req_flow(rk, flow_ref(fid), "requirement_evidence_flow")
