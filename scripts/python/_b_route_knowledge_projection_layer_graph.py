"""Knowledge projection layer graph."""

from __future__ import annotations

from typing import Any
import _b_route_knowledge_projection_binding_task_nodes as _binding_task_nodes
import _b_route_knowledge_projection_committed_plan_nodes as _committed_plan_nodes
import _b_route_knowledge_projection_declared_mvg_nodes as _declared_mvg_nodes


def _project_source_nodes(_owner, ctx, add):
    source_set = _owner._load_document(ctx, _owner.SOURCE_SET_PATH)
    source_digests: dict[str, set[str]] = {}

    def source_digest(path: str) -> set[str]:
        # Accept raw bytes and LF-normalized bytes so Windows CRLF checkouts of
        # an unchanged committed source are not misreported as stale.
        if path not in source_digests:
            raw = ctx.read_any(path)
            source_digests[path] = set() if raw is None else {
                _owner.hashlib.sha256(raw).hexdigest(), _owner.hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()}
        return source_digests[path]

    if isinstance(source_set, dict):
        strings: list[str] = []
        _owner._walk_strings(source_set.get("sources", source_set), strings)
        for text in sorted({s for s in strings if s.endswith((".md", ".txt", ".json")) and "/" in s})[:200]:
            node = add(_owner._node("source", text, source_path=text, original_locator=_owner.SOURCE_SET_PATH,
                             resource_exists=ctx.exists_any(text)))
            node["implementation_state"] = "not_applicable_non_flow"
    blocks_doc = _owner._load_document(ctx, _owner.SOURCE_BLOCKS_PATH)
    for block in _owner._rows(blocks_doc, "blocks"):
        block_id = _owner._id(block.get("block_id"))
        if block_id is None:
            continue
        path = block.get("source_path")
        node = add(_owner._node("source", block_id, source_path=path, original_locator=_owner.SOURCE_BLOCKS_PATH,
                         implementation_state="not_applicable_non_flow"))
        expected = str(block.get("source_sha256") or "").removeprefix("sha256:")
        if type(path) is str and expected:
            actual = source_digest(path)
            if expected not in actual:
                node["planning_state"] = "stale"
                entry = ctx.issue("stale", _owner.codec.ReasonCode.INPUT_STALE, _owner.codec.Stage.TARGET, block_id,
                                  {"path": path, "sha256": expected}, {"path": path, "sha256": sorted(actual) or None},
                                  _owner.SOURCE_BLOCKS_PATH, blocking=False, subject={"kind": "source", "id": block_id})
                node["diagnostics"].append(entry["diagnostic"])


def _project_topology_requirements_and_capabilities(_owner, ctx, add, edge):
    requirements_doc = None
    requirements_path = None
    for candidate in _owner.REQUIREMENT_PATHS:
        if ctx.exists_any(candidate):
            requirements_path = candidate
            requirements_doc = _owner._load_document(ctx, candidate)
            break
    for row in _owner._rows(requirements_doc, "requirements"):
        rid = _owner._id(row.get("requirement_id")) or _owner._id(row.get("id"))
        if rid is None:
            continue
        sink = row.get("sink_policy") if type(row.get("sink_policy")) is str else ""
        node = add(_owner._node("requirement", rid, original_locator=requirements_path, statement=row.get("statement"),
                         sink_policy=sink or None))
        if sink in _owner.NON_FLOW_SINKS:
            node.update(planning_state="non_flow_governed", implementation_state="not_applicable_non_flow",
                        verification_destination={"sink_kind": sink})
        for block_id in _owner._ids(row.get("source_block_ids")):
            edge(("source", block_id), ("requirement", rid), "projects_to")
        for cap in _owner._ids(row.get("capability_ids")):
            edge(("requirement", rid), ("capability", cap), "grouped_by")
    capabilities_doc = _owner._load_document(ctx, _owner.CAPABILITIES_PATH)
    for row in _owner._rows(capabilities_doc, "capabilities"):
        cid = _owner._id(row.get("capability_id"))
        if cid is None:
            continue
        add(_owner._node("capability", cid, title=row.get("title"), original_locator=_owner.CAPABILITIES_PATH))
        for rid in _owner._ids(row.get("requirement_ids")):
            edge(("requirement", rid), ("capability", cid), "grouped_by")
    edges_doc = _owner._load_document(ctx, _owner.TOPOLOGY_EDGES_PATH)
    topology_edge_count = len(_owner._rows(edges_doc, "edges"))
    return topology_edge_count


def _build_layers(
    _owner, ctx: _Context, chain: dict[str, Any], provenance: dict[str, Any],
    backlinks: list[dict[str, Any]],
) -> dict[str, Any]:
    layers: dict[str, list[dict[str, Any]]] = {name: [] for name in (
        "sources", "requirements", "capabilities", "flows", "four_parts", "tasks",
        "contracts", "scenes", "obligations")}
    edges: list[dict[str, str]] = []
    index: dict[tuple[str, str], dict[str, Any]] = {}

    def add(node: dict[str, Any]) -> dict[str, Any]:
        key = (node["kind"], node["id"])
        if key in index:
            return index[key]
        index[key] = node
        layers[{"source": "sources", "requirement": "requirements", "capability": "capabilities",
                "flow": "flows", "four_part": "four_parts", "task": "tasks", "contract": "contracts",
                "scene": "scenes", "obligation": "obligations"}[node["kind"]]].append(node)
        return node

    def edge(src: tuple[str, str], dst: tuple[str, str], relation: str) -> None:
        edges.append({"from": f"{src[0]}:{src[1]}", "to": f"{dst[0]}:{dst[1]}", "relation": relation})

    # Layer 1: sources (Chapter 3 source set + source blocks + plan source identity).
    _project_source_nodes(_owner, ctx, add)

    # Layer 2/3: topology requirements and capabilities.
    topology_edge_count = _project_topology_requirements_and_capabilities(_owner, ctx, add, edge)

    # Layer 6 (read early): Taskmaster tasks and views.
    task_index = _binding_task_nodes._project_taskmaster_nodes(_owner, ctx, add)

    # B-route plans: requirements, flows, four-parts, non-Flow governance.
    (
        task_bindings, task_plans, task_scopes, flow_bindings, flow_tasks, requirement_tasks,
        binding_obligations, implementation_objects, stale_plans,
    ) = _binding_task_nodes._project_verified_binding_index(_owner, ctx, chain)

    origin_tasks = _owner._origin_tasks(chain)

    _committed_plan_nodes._project_committed_plan_nodes(_owner,
        ctx, chain, stale_plans, add, edge, edges, requirement_tasks, task_index, flow_bindings, flow_tasks,
    )
    _binding_task_nodes._mark_governed_task_membership(_owner, task_index, task_bindings, task_plans, task_scopes, origin_tasks, edge)

    # MVG manifests: flows, obligations, contracts and scenes.
    manifests = _declared_mvg_nodes._project_mvg_manifest_nodes(_owner, ctx, task_index, add, edge)
    _declared_mvg_nodes._project_verified_binding_obligations(_owner, binding_obligations, layers, add, edge)

    # Contracts and scenes from bindings, tasks and manifests.
    _binding_task_nodes._project_implementation_resources(_owner, ctx, implementation_objects, task_index, add, edge, edges)

    _owner._credit_runtime(ctx, layers, manifests, backlinks, provenance, task_index)
    return {"layers": layers, "edges": edges, "manifests": manifests, "index": index,
            "topology_edge_count": topology_edge_count, "task_index": task_index}


def _flow_for(_owner, plan: dict[str, Any], rid: str) -> bool:
    definitions = plan.get("definitions") if isinstance(plan.get("definitions"), dict) else {}
    return any(isinstance(flow, dict) and rid in _owner._ids(flow.get("requirement_ids"))
               for flow in _owner._as_list(definitions.get("flows")))
