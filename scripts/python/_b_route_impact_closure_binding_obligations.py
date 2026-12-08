"""Governed impact closure binding obligations."""

from __future__ import annotations


def _link_binding_mappings(_owner, graph, root, pid, doc, part, stage, brev, auth, plan_key, flow_ref):
    for mapping in _owner._binding_task_mappings(doc):
        if type(mapping) is not dict:
            continue
        tids = _owner._task_ids([mapping.get("task_id")])
        if not tids:
            continue
        tk = graph.node("task", tids[0], partition=part, authority=auth)
        graph.edge(tk, plan_key, "task_plan", auth, part)
        for fid in _owner._str_ids(mapping.get("flow_ids")):
            fk = flow_ref(fid)
            graph.edge(tk, fk, "task_flow", auth, part)
            graph.edge(fk, tk, "flow_task", auth, part)
            graph.nodes[tk]["links"].add(fk)
        for rid in _owner._str_ids(mapping.get("requirement_ids")):
            rk = graph.node("requirement", rid)
            graph.edge(tk, rk, "task_requirement", auth, part)
            graph.edge(rk, tk, "requirement_task", auth, part)
        for oid in _owner._str_ids(mapping.get("obligation_ids")):
            ok = graph.node("obligation", f"{pid}:{oid}", partition=part, authority=auth)
            graph.edge(tk, ok, "task_obligation", auth, part)
            graph.edge(ok, tk, "obligation_task", auth, part)
            graph.nodes[tk]["links"].add(ok)
        for kind in _owner._str_ids(mapping.get("part_kinds")):
            graph.edge(graph.node("part", f"{pid}:{kind}", partition=part), tk, "part_task", auth, part)
    for item in doc.get("parts") or []:
        if type(item) is dict and type(item.get("kind")) is str:
            pk = graph.node("part", f"{pid}:{item['kind']}", partition=part, authority=auth)
            graph.edge(pk, plan_key, "part_plan", auth, part)
    for item in doc.get("implementation_objects") or []:
        if type(item) is not dict or type(item.get("id")) is not str:
            continue
        ik = graph.node("implementation_object", f"{pid}:{item['id']}", partition=part, authority=auth)
        graph.owner(ik, pid, "implementation_object", item["id"], brev)
        existing = item.get("availability") == "existing"
        graph.nodes[ik]["flags"].add("existing" if existing else "planned")
        for tid in _owner._task_ids(item.get("responsible_task_ids")):
            tk = graph.node("task", tid)
            graph.edge(ik, tk, "implementation_task", auth, part)
            graph.edge(tk, ik, "task_implementation_object", auth, part)
        part_kind = _owner.IMPL_PART.get(item.get("kind"), "domain_rules")
        graph.edge(ik, graph.node("part", f"{pid}:{part_kind}", partition=part), "implementation_part", auth, part)
        target = item.get("target_ref")
        if target is not None:
            _owner._link_owned(graph, root, target, ik, "target_ref", auth, part, "4", require_exists=existing)
        elif existing:
            graph.gap(ik, "unresolved_target_ref", "4", auth, part, trigger="always")


def _link_binding_obligations(_owner, graph, root, pid, doc, part, stage, brev, auth, flow_ref):
    for item in doc.get("obligations") or []:
        if type(item) is not dict or type(item.get("id")) is not str:
            continue
        ok = graph.node("obligation", f"{pid}:{item['id']}", partition=part, authority=auth)
        graph.owner(ok, pid, "obligation", item["id"], brev)
        responsibility = item.get("responsibility")
        stage5_meta = _owner._tag_payload(responsibility, _owner.STAGE5_OBL_PREFIX, (_owner.STAGE4_OBL_PREFIX,))
        stage4_meta = _owner._tag_payload(responsibility, _owner.STAGE4_OBL_PREFIX, (_owner.STAGE5_OBL_PREFIX,))
        for meta in (stage5_meta, stage4_meta):
            if meta.get("__malformed__"):
                graph.gap(ok, "malformed_obligation_metadata", stage, auth, part, trigger="always")
        if stage5_meta.get("category") == "out_of_scope_future":
            graph.nodes[ok]["flags"].add("out_of_scope_future")
        future = set(_owner._str_ids(stage5_meta.get("out_of_scope_future_flow_ids")))
        flow_ids = list(dict.fromkeys(_owner._str_ids(item.get("flow_ids")) + _owner._meta_ids(stage5_meta, "flow_ids")
                                      + _owner._meta_ids(stage4_meta, "flow_ids")))
        for fid in flow_ids:
            fk = flow_ref(fid)
            graph.edge(fk, ok, "flow_obligation", auth, part)
            graph.nodes[ok]["links"].add(fk)
            if fid in future or "out_of_scope_future" in graph.nodes[ok]["flags"]:
                graph.nodes[fk]["flags"].add("out_of_scope_future")
        for rid in _owner._str_ids(item.get("requirement_ids")):
            graph.edge(graph.node("requirement", rid), ok, "requirement_obligation", auth, part)
        test_ids = list(dict.fromkeys(_owner._str_ids(item.get("test_ids")) + _owner._meta_ids(stage5_meta, "test_ids")
                                      + _owner._meta_ids(stage4_meta, "test_ids")))
        for test_id in test_ids:
            tk = graph.node("test", test_id)
            graph.pending.append(("test", tk, part, auth, pid))
            graph.edge(ok, tk, "obligation_test", auth, part)
            graph.nodes[ok]["links"].add(tk)
        verified = False
        for ref in item.get("verification_refs") or []:
            _paths, exists = _owner._link_owned(graph, root, ref, ok, "verification_ref", auth, part, "5")
            verified = verified or exists
        if verified:
            graph.nodes[ok]["flags"].add("verified_refs")
