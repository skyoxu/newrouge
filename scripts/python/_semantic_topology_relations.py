"""Walk registered deterministic topology relations."""

from __future__ import annotations

from typing import Any


def resolve_relation_closure(
    m,
    *,
    source_blocks: Any,
    requirements: Any,
    capabilities: Any,
    edges: Any,
    seed_nodes: list[tuple[str, str]],
    tasks: Any,
    allowed_node_types: set[str] | None,
    traversal_rules: frozenset[tuple[str, str, str, str]] | None,
    acceptance: Any,
) -> dict[str, Any]:
    """Resolve a deterministic, read-only closure over registered topology edges."""

    nodes, problems = _closure_nodes(m, source_blocks, requirements, capabilities, tasks, acceptance)
    adjacency, normalized_edges = _closure_adjacency(m, edges, nodes, problems, traversal_rules)
    seeds = sorted({(str(kind).casefold(), str(node_id)) for kind, node_id in seed_nodes})
    for seed in seeds:
        if seed not in nodes:
            problems.append({"kind": "seed_node_missing", "node_type": seed[0], "node_id": seed[1]})
    reached = {seed for seed in seeds if seed in nodes}
    traversed: dict[tuple[str, str, str, str, str], dict[str, str]] = {}
    frontier = list(sorted(reached))
    while frontier:
        current = frontier.pop(0)
        for neighbor, edge in sorted(adjacency.get(current, []), key=lambda item: (
                item[0], item[1]["relation"], item[1]["source_type"],
                item[1]["source_id"], item[1]["target_type"], item[1]["target_id"])):
            if neighbor not in nodes or (allowed_node_types is not None and neighbor[0] not in allowed_node_types):
                continue
            key = (edge["source_type"], edge["source_id"], edge["target_type"],
                   edge["target_id"], edge["relation"])
            traversed[key] = edge
            if neighbor not in reached:
                reached.add(neighbor)
                frontier.append(neighbor)
    return {
        "schema_version": "newrouge.semantic-topology-closure.v1",
        "resolver_revision": "registered-edge-closure.v1",
        "seed_nodes": [{"type": kind, "id": node_id} for kind, node_id in seeds],
        "nodes": [{"type": kind, "id": node_id} for kind, node_id in sorted(reached)],
        "edges": [traversed[key] for key in sorted(traversed)],
        "problems": sorted(problems, key=lambda row: m.json.dumps(row, sort_keys=True)),
    }


def _closure_nodes(m, source_blocks, requirements, capabilities, tasks, acceptance):
    node_rows = {
        "source_block": m._rows(source_blocks, "blocks", "source_blocks"),
        "requirement": m._rows(requirements, "requirements", "semantic_requirements", "atoms"),
        "capability": m._rows(capabilities, "capabilities"),
        "task": m._rows(tasks, "tasks"),
        "acceptance": m._rows(acceptance, "acceptance"),
    }
    nodes: set[tuple[str, str]] = set()
    problems: list[dict[str, Any]] = []
    for kind, rows in node_rows.items():
        for row in rows:
            node_id = m._node_id(kind, row)
            if node_id is None:
                problems.append({"kind": "missing_node_id", "node_type": kind})
            elif (kind, node_id) in nodes:
                problems.append({"kind": "duplicate_node_id", "node_type": kind, "id": node_id})
            else:
                nodes.add((kind, node_id))

    # External sinks are declared by Requirement authority, never inferred from
    # arbitrary edge endpoints. Shared sinks are boundaries, not new ownership.
    for requirement in node_rows["requirement"]:
        for sink in requirement.get("non_task_sinks", []):
            if not isinstance(sink, dict):
                problems.append({"kind": "invalid_non_task_sink"})
                continue
            kind, node_id = sink.get("type"), sink.get("id")
            if kind in {"global_constraint", "quality_gate", "adr", "deferred", "exclusion"} and node_id:
                nodes.add((kind, str(node_id)))
    return nodes, problems



def _closure_adjacency(m, edges, nodes, problems, traversal_rules):
    adjacency: dict[tuple[str, str], list[tuple[tuple[str, str], dict[str, str]]]] = {}
    normalized_edges: list[dict[str, str]] = []
    for edge in m._rows(edges, "edges"):
        source_type, source_id = m._edge_endpoint(edge, "source")
        target_type, target_id = m._edge_endpoint(edge, "target")
        relation = edge.get("relation")
        if not all(isinstance(value, str) and value for value in
                   (source_type, source_id, target_type, target_id, relation)):
            problems.append({"kind": "invalid_edge_shape"})
            continue
        left, right = (source_type.casefold(), source_id), (target_type.casefold(), target_id)
        row = {"source_type": left[0], "source_id": left[1],
               "target_type": right[0], "target_id": right[1], "relation": relation}
        normalized_edges.append(row)
        for endpoint in (left, right):
            if endpoint not in nodes:
                problems.append({"kind": "edge_endpoint_missing", "node_type": endpoint[0],
                                 "node_id": endpoint[1], "relation": relation})
        if traversal_rules is None or (left[0], relation, right[0], "forward") in traversal_rules:
            adjacency.setdefault(left, []).append((right, row))
        if traversal_rules is None or (right[0], relation, left[0], "reverse") in traversal_rules:
            adjacency.setdefault(right, []).append((left, row))
    return adjacency, normalized_edges
