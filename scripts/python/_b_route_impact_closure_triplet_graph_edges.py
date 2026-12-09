"""Governed impact closure triplet graph edges."""

from __future__ import annotations

from pathlib import Path


def _link_impact_task_views(_owner, graph, root):
    for view, rel in _owner.VIEW_PATHS:
        try:
            loaded = _owner._read_json(root, rel)
        except _owner.codec.CodecError:
            graph.gap(f"triplet:{rel}", "triplet_unreadable", "3C", rel, "governance", trigger="always")
            continue
        if loaded is None:
            continue
        if type(loaded[0]) is not list:
            graph.gap(f"triplet:{rel}", "triplet_unreadable", "3C", rel, "governance", trigger="always")
            continue
        for entry in loaded[0]:
            if type(entry) is not dict:
                continue
            tids = _owner._task_ids([entry.get("taskmaster_id")])
            if not tids:
                continue
            tid = tids[0]
            part = f"task:{tid}"
            auth = f"triplet:{rel}"
            tk = graph.node("task", tid, partition=part)
            projection = _owner._strip_volatile(entry)
            graph.add_input("task_view", f"{rel}#{view}:{tid}", [part], _owner._canonical_bytes(projection), projection,
                            "task_definition_projection_no_status")
            for field, category in (("contractRefs", "contract"), ("overlay_refs", None), ("test_refs", "test")):
                values = entry.get(field) if type(entry.get(field)) is list else []
                for value in values:
                    if type(value) is not str or not value.strip():
                        continue
                    if "/" in value:
                        path = _owner._try_path(value)
                        if path is None or not _owner._file_exists(root, path):
                            graph.gap(tk, f"unresolved_triplet_{field}", "3C", auth, part, trigger="always")
                        if path:
                            graph.edge(graph.path_node(path, category=category), tk, "triplet_" + field, auth, part)
                    elif field == "contractRefs":
                        targets = _owner._resolve_contract_symbol(graph, root, value)
                        if not targets:
                            graph.gap(tk, "unresolved_contract_ref", "4", auth, part, trigger="always")
                        for path in targets:
                            graph.edge(graph.path_node(path, category="contract"), tk, "triplet_contractRefs",
                                       auth, part)
            for dep in _owner._task_ids(entry.get("depends_on")):
                graph.edge(graph.node("task", dep), tk, "task_dependency", auth, part)
                graph.topo_edge(f"task:{dep}", tk)


def _process_triplet(_owner, graph: _Graph, root: Path) -> None:
    try:
        loaded = _owner._read_json(root, _owner.TASKS_PATH)
    except _owner.codec.CodecError:
        loaded = None
        graph.gap(f"triplet:{_owner.TASKS_PATH}", "triplet_unreadable", "3C", _owner.TASKS_PATH, "governance", trigger="always")
    else:
        if loaded is None:
            graph.gap(f"triplet:{_owner.TASKS_PATH}", "triplet_missing", "3C", _owner.TASKS_PATH, "governance", trigger="always")
    if loaded is not None:
        doc, _raw = loaded
        tasks = None
        if type(doc) is dict:
            master = doc.get("master")
            tasks = master.get("tasks") if type(master) is dict else doc.get("tasks")
        elif type(doc) is list:
            tasks = doc
        if type(tasks) is not list:
            graph.gap(f"triplet:{_owner.TASKS_PATH}", "triplet_unreadable", "3C", _owner.TASKS_PATH, "governance", trigger="always")
            tasks = []
        for task in tasks:
            if type(task) is not dict:
                continue
            tids = _owner._task_ids([task.get("id")])
            if not tids:
                continue
            tid = tids[0]
            part = f"task:{tid}"
            tk = graph.node("task", tid, partition=part, authority=f"triplet:{_owner.TASKS_PATH}")
            graph.nodes[tk]["flags"].add("in_triplet")
            graph.owner(tk, None, "task", tid, None)
            projection = _owner._strip_volatile(task)
            graph.add_input("task_definition", f"{_owner.TASKS_PATH}#task:{tid}", [part], _owner._canonical_bytes(projection),
                            projection, "task_definition_projection_no_status")
            for dep in _owner._task_ids(task.get("dependencies")):
                graph.edge(graph.node("task", dep), tk, "task_dependency", f"triplet:{_owner.TASKS_PATH}", part)
                graph.topo_edge(f"task:{dep}", tk)
    _link_impact_task_views(_owner, graph, root)


def _process_origins(_owner, graph: _Graph, root: Path) -> None:
    try:
        loaded = _owner._read_json(root, _owner.ORIGINS_PATH)
    except _owner.codec.CodecError:
        graph.gap(f"origins:{_owner.ORIGINS_PATH}", "origins_unreadable", "3C", _owner.ORIGINS_PATH, "governance", trigger="always")
        return
    if loaded is None:
        return
    if type(loaded[0]) is not dict:
        graph.gap(f"origins:{_owner.ORIGINS_PATH}", "origins_unreadable", "3C", _owner.ORIGINS_PATH, "governance", trigger="always")
        return
    header = {k: loaded[0].get(k) for k in ("schema_version", "origins_id", "frozen_legacy_refs")}
    graph.add_input("origins_header", f"{_owner.ORIGINS_PATH}#governance", ["governance"], _owner._canonical_bytes(header), header,
                    "origins_structure_without_revision")
    for entry in loaded[0].get("tasks") or []:
        if type(entry) is not dict:
            continue
        tids = _owner._task_ids([entry.get("task_id")])
        if not tids:
            continue
        part = f"task:{tids[0]}"
        auth = f"origins:{_owner.ORIGINS_PATH}"
        tk = graph.node("task", tids[0], partition=part, authority=auth)
        graph.add_input("task_origin", f"{_owner.ORIGINS_PATH}#task:{tids[0]}", [part], _owner._canonical_bytes(entry), entry,
                        "canonical_json")
        for ref in entry.get("source_refs") or []:
            _owner._link_owned(graph, root, ref, tk, "origin_source_ref", auth, part, "3C")
        for ref in entry.get("plan_refs") or []:
            if type(ref) is dict and type(ref.get("entity_id")) is str:
                graph.edge(tk, graph.node("plan", ref["entity_id"]), "task_origin_plan", auth, part)
