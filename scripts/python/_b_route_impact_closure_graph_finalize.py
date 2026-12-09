"""Governed impact closure graph finalize."""

from __future__ import annotations


def _finalize(_owner, graph: _Graph) -> None:
    for kind, key, part, auth, _pid in graph.pending:
        flags = graph.nodes[key]["flags"]
        if kind == "flow" and not flags & {"plan_declared", "manifest_declared"}:
            graph.gap(key, "unresolved_flow_ref", "4", auth, part)
        elif kind == "test" and "manifest_test" not in flags:
            graph.gap(key, "unresolved_test_ref", "5", auth, part)
        elif kind == "definition" and "defined" not in flags:
            graph.gap(key, "unresolved_definition_owner", "3B", auth, part)
    for key in sorted(graph.nodes):
        rec = graph.nodes[key]
        if rec["kind"] not in _owner.OWNED_DEFINITION_KINDS:
            continue
        local = rec["id"] if rec["kind"] == "flow" else rec["id"].split(":", 1)[-1]
        owner = graph.def_owners.get((rec["kind"], local))
        if owner is None:
            continue
        owner_pid, owner_rev = owner
        declared = rec["semantic_owner"]["owner_plan_id"] if rec["semantic_owner"] else None
        if declared is not None and declared != owner_pid:
            graph.gap(key, "definition_owner_conflict", "3B", _owner.CATALOG_PATH, f"plan:{declared}")
        rec["semantic_owner"] = {"owner_plan_id": owner_pid, "kind": rec["kind"], "id": local, "revision": owner_rev}
    for rec in graph.nodes.values():
        kind, flags = rec["kind"], rec["flags"]
        if kind == "flow":
            # Monotonic: an active Flow with implemented tests stays current regardless of new planned objects.
            current = "implemented_test" in flags and "declared_planned" not in flags
        elif kind == "test":
            current = "implemented" in flags
        elif kind == "task":
            current = "in_triplet" in flags
        elif kind == "implementation_object":
            current = "existing" in flags
        elif kind == "other_verification":
            current = "files_exist" in flags
        else:
            current = True
        rec["availability"] = "current" if current else "planned"
    for kind in ("obligation", "requirement"):
        for rec in graph.nodes.values():
            if rec["kind"] != kind:
                continue
            linked = [graph.nodes[k]["availability"] for k in rec["links"] if k in graph.nodes]
            if kind == "obligation" and "out_of_scope_future" in rec["flags"]:
                current = False
            else:
                current = "current" in linked or "verified_refs" in rec["flags"]
            rec["availability"] = "current" if current else "planned"
    for rec in graph.nodes.values():
        if rec["kind"] == "task":
            backs = [graph.nodes[k] for k in rec["links"] if k in graph.nodes
                     and graph.nodes[k]["kind"] in ("flow", "obligation", "test")]
            rec["regression"] = rec["availability"] == "current" and any(
                b["availability"] == "current" for b in backs)
        else:
            rec["regression"] = rec["availability"] == "current"
        if rec["semantic_owner"] is None:
            rec["semantic_owner"] = {"owner_plan_id": None, "kind": rec["kind"], "id": rec["id"], "revision": None}
    graph.gaps.sort(key=lambda g: (g["partition_key"], g["entity"], g["reason"]))
