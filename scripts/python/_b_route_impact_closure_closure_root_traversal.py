"""Governed impact closure closure root traversal."""

from __future__ import annotations

from typing import Any


def _trace_impact_change_roots(_owner, graph, root, parsed_roots, extra_expansions, root_displays, unknown_items, record):
    pending_expansions: list[tuple[str, str, str, list[str]]] = []
    ordered_roots = sorted(parsed_roots, key=lambda r: (r["kind"], r["id"]))
    for parsed in ordered_roots:
        display = f"{parsed['kind']}:{parsed['id']}"
        root_displays.append(display)
        keys, unknown = _owner._resolve_root(graph, root, parsed)
        if parsed["kind"] == "plan" and keys:
            keys = sorted(set(keys) | set(_owner._expansion_seeds(graph, f"plan:{parsed['id']}")))
        if unknown is not None:
            unknown_items.append({k: unknown[k] for k in ("entity", "reason", "owning_stage", "authority_ref", "partition_key")})
            pending_expansions.append(("global", unknown["reason"], display, [display]))
            continue
        for key in keys:
            parents = _owner._bfs(graph, [key])
            for target in parents:
                witness = _owner._path_to(parents, target)
                witness[0] = {"node": witness[0]["node"], "via_edge": "change_root", "authority": display}
                record(target, display, witness, "reverse_edge")
    for reason, entity in extra_expansions:
        unknown_items.append({"entity": entity, "reason": reason, "owning_stage": "3B", "authority_ref": None,
                              "partition_key": "governance"})
        pending_expansions.append(("global", reason, entity, sorted(root_displays)))
    return ordered_roots, pending_expansions


def _expand_impact_gaps(
    _owner, graph, reached, pending_expansions, root_displays, unknown_items, expansion_reasons,
    record,
):
    triggered: set[int] = set()
    expanded_scopes: set[str] = set()
    while True:
        for index, gap in enumerate(graph.gaps):
            if index in triggered:
                continue
            hit = gap["trigger"] == "always" or gap["entity"] in reached or any(
                gap["partition_key"] in graph.nodes[k]["partitions"] for k in reached if k in graph.nodes)
            if not hit:
                continue
            triggered.add(index)
            unknown_items.append({k: gap[k] for k in ("entity", "reason", "owning_stage", "authority_ref", "partition_key")})
            always = gap["trigger"] == "always" or gap["partition_key"] == "governance"
            scope = "global" if always else gap["partition_key"]
            pending_expansions.append((scope, gap["reason"], gap["entity"], sorted(root_displays)))
        if not pending_expansions:
            break
        scope, reason, entity, causes = pending_expansions.pop(0)
        expansion_reasons.append(f"{reason}:{entity}->{scope}")
        if scope in expanded_scopes:
            continue
        expanded_scopes.add(scope)
        parents = _owner._bfs(graph, _owner._expansion_seeds(graph, scope))
        for target in parents:
            chain = _owner._path_to(parents, target)
            witness = [{"node": causes[0], "via_edge": "change_root", "authority": causes[0]},
                       {"node": chain[0]["node"], "via_edge": "conservative_expansion", "authority": reason}] + chain[1:]
            for cause in causes:
                record(target, cause, witness, "conservative_expansion", reason)


def _impact_entity_records(_owner, graph, reached):
    lists: dict[str, list[dict[str, Any]]] = {name: [] for _, name in _owner.REPORTED_LISTS}
    list_by_kind = dict(_owner.REPORTED_LISTS)
    shared_rules = []
    covered: set[str] = {"governance"}
    for key in sorted(reached):
        rec = graph.nodes.get(key)
        if rec is None:
            continue
        covered |= rec["partitions"]
        info = reached[key]
        authorities = sorted(rec["authorities"])
        base = {
            "entity_kind": rec["kind"],
            "entity_id": rec["id"],
            "availability": rec["availability"],
            "immediate_regression_required": rec["regression"],
            "semantic_owner": rec["semantic_owner"],
            "source_refs": authorities,
            "plan_revisions": [a for a in authorities if a.startswith("plan:")],
            "binding_revisions": [a for a in authorities if a.startswith("binding:")],
            "manifest_refs": sorted({a.split(":", 1)[1] for a in authorities if a.startswith("manifest:")}),
            "partition_keys": sorted(rec["partitions"]),
            "root_causes": sorted(info["roots"]),
            "witness_path": info["witness"],
            "reached_by": info["via"],
            "unknown_flags": sorted(info["flags"]),
        }
        if rec["kind"] in _owner.OBL_LINK_KINDS:
            base["obligation_ids"] = sorted(graph.nodes[o]["id"] for o in graph.obl_links.get(key, ()))
        if rec["kind"] in list_by_kind:
            lists[list_by_kind[rec["kind"]]].append(base)
        elif rec["kind"] in _owner.DEFINITION_KINDS:
            shared_rules.append({k: base[k] for k in ("entity_kind", "entity_id", "semantic_owner", "root_causes",
                                                       "witness_path", "source_refs")})
    return lists, shared_rules, covered
