"""Governed impact closure manifest flows."""

from __future__ import annotations


def _link_manifest_tests(_owner, graph, root, doc, part, auth):
    tests = {}
    for test in doc.get("tests") or []:
        if type(test) is not dict or type(test.get("id")) is not str:
            continue
        tk = graph.node("test", test["id"], partition=part, authority=auth)
        graph.owner(tk, None, "test", test["id"], None)
        rec = graph.nodes[tk]
        rec["flags"].add("manifest_test")
        implemented = test.get("state", test.get("status")) == "implemented"
        rec["flags"].add("implemented" if implemented else "planned_test")
        tests[test["id"]] = implemented
        path = _owner._try_path(test.get("path"))
        if path:
            graph.edge(graph.path_node(path, category="test"), tk, "test_path", auth, part)
            if implemented and not _owner._file_exists(root, path):
                graph.gap(tk, "unresolved_test_path", "5", auth, part, trigger="always")
            for imported in _owner._scan_test_imports(root, path):
                graph.edge(graph.path_node(imported), tk, "test_infra_import", auth, part)
        elif test.get("path") is not None:
            graph.gap(tk, "unresolved_test_path", "5", auth, part, trigger="always")
    return tests


def _link_manifest_flows(_owner, graph, root, doc, part, auth, mk, tests):
    for flow in doc.get("flows") or []:
        if type(flow) is not dict or type(flow.get("id")) is not str:
            continue
        fid = flow["id"]
        fk = graph.node("flow", fid, partition=part, authority=auth)
        rec = graph.nodes[fk]
        rec["flags"].add("manifest_declared")
        if "planned" in (flow.get("state"), flow.get("status"), flow.get("availability")):
            rec["flags"].add("declared_planned")
        graph.edge(mk, fk, "manifest_flow", auth, part)
        test_ids = _owner._str_ids(flow.get("test_ids"))
        for handoff in flow.get("handoffs") or []:
            if type(handoff) is dict:
                test_ids.extend(t for t in _owner._str_ids(handoff.get("test_ids")) if t not in test_ids)
        for test_id in test_ids:
            tk = graph.node("test", test_id)
            graph.edge(fk, tk, "flow_test", auth, part)
            graph.nodes[fk]["links"].add(tk)
            if test_id not in tests:
                graph.gap(tk, "unresolved_test_ref", "5", auth, part)
            elif tests[test_id] and "declared_planned" not in rec["flags"]:
                rec["flags"].add("implemented_test")
        for rid in _owner._str_ids(flow.get("requirement_ids")):
            rk = graph.node("requirement", rid)
            graph.edge(rk, fk, "requirement_flow", auth, part)
            graph.edge(fk, rk, "flow_requirement", auth, part)
            graph.nodes[rk]["links"].add(fk)
        for cap in _owner._str_ids(flow.get("capability_refs")) + _owner._str_ids(flow.get("capability_ids")):
            graph.edge(graph.node("capability", cap), fk, "capability_flow", auth, part)
        for tid in _owner._task_ids(flow.get("task_ids")):
            tk = graph.node("task", tid)
            graph.edge(tk, fk, "task_flow", auth, part)
            graph.edge(fk, tk, "flow_task", auth, part)
            graph.nodes[tk]["links"].add(fk)
        for value in flow.get("source_paths") or []:
            path = _owner._try_path(value)
            if path is None or not _owner._file_exists(root, path):
                graph.gap(fk, "unresolved_source_path", "5", auth, part, trigger="always")
            if path is None:
                continue
            pk = graph.path_node(path)
            graph.edge(pk, fk, "source_path_flow", auth, part)
            if graph.nodes[pk]["kind"] == "test_infra":
                for test_id in test_ids:
                    graph.edge(pk, graph.node("test", test_id), "test_infra_test", auth, part)
        for handoff in flow.get("handoffs") or []:
            if type(handoff) is not dict:
                continue
            producer = _owner._task_ids([handoff.get("producer_task")])
            receivers = list(dict.fromkeys(_owner._task_ids([handoff.get("consumer_task"), handoff.get("owner_task")])))
            for upstream in producer:
                for downstream in receivers:
                    if upstream != downstream:
                        graph.edge(graph.node("task", upstream), graph.node("task", downstream), "handoff_task",
                                   auth, part)
                    graph.topo_edge(f"task:{upstream}", f"task:{downstream}")
            contract = _owner._try_path(handoff.get("contract_ref"))
            if contract:
                ck = graph.path_node(contract, category="contract")
                graph.edge(ck, fk, "handoff_contract_flow", auth, part)
                for downstream in receivers:
                    graph.edge(ck, graph.node("task", downstream), "handoff_contract_task", auth, part)
                if not _owner._file_exists(root, contract):
                    graph.gap(ck, "unresolved_contract_ref", "4", auth, part, trigger="always")
            elif handoff.get("contract_ref") is not None:
                graph.gap(fk, "unresolved_contract_ref", "4", auth, part, trigger="always")
