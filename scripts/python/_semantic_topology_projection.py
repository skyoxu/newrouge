"""Build semantic topology views and task traces."""

from __future__ import annotations

from typing import Any


def build_topology_view(
    m,
    identity: dict[str, Any],
    manifest: dict[str, Any],
    source_blocks_doc: Any,
    requirements_doc: Any,
    capabilities_doc: Any,
    edges_doc: Any,
    task_details: list[dict[str, Any]] | None,
    problems: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    problems = list(problems or [])
    source_blocks = m._rows(source_blocks_doc, "blocks", "source_blocks")
    requirements = m._rows(requirements_doc, "requirements", "semantic_requirements", "atoms")
    capabilities = m._rows(capabilities_doc, "capabilities")
    edges = list(m._rows(edges_doc, "edges"))
    formal_edges = list(edges)
    tasks = m._task_rows(task_details)
    acceptance = m._acceptance_rows(task_details)

    overlay_nodes, contract_nodes = _declared_constraints(edges, tasks, problems)
    _validate_view_references(m, source_blocks, requirements, capabilities, tasks, problems)
    task_trace, sink_requirements, acceptance_origins = _trace_view(
        m, tasks, acceptance, edges, requirements, capabilities, problems,
    )
    delivery, unresolved, orphan, requirement_view = _project_requirements(m, requirements, sink_requirements)
    source_revision, fresh = _verify_main_revision(identity, manifest, problems)
    relation_closures = _resolve_view_closures(
        m, tasks, task_details, formal_edges, source_blocks, requirements, capabilities, acceptance, problems,
    )
    serial_trace = {
        task_id: {key: sorted(values) for key, values in trace.items()}
        for task_id, trace in task_trace.items()
    }
    return {
        "schema_version": "newrouge.semantic-topology-view.v1",
        "available": True,
        "fresh": fresh and not problems,
        "identity": identity,
        "status": "fresh" if fresh and not problems else "stale_or_concern",
        "manifest": {
            "schema_version": manifest.get("schema_version"),
            "source_revision": source_revision,
            "schema_revision": manifest.get("schema_revision"),
            "generator_revision": manifest.get("generator_revision"),
        },
        "nodes": {
            "source_blocks": source_blocks,
            "requirements": requirement_view,
            "capabilities": capabilities,
            "tasks": tasks,
            "acceptance": acceptance,
            "overlays": sorted(overlay_nodes.values(), key=lambda row: row["id"]),
            "contracts": sorted(contract_nodes.values(), key=lambda row: row["id"]),
        },
        "edges": edges,
        "relation_closures": relation_closures,
        "task_trace": serial_trace,
        "summary": {
            "source_blocks": len(source_blocks),
            "delivery_requirements": len(delivery),
            "requirements_with_sink": len([
                r for r in delivery
                if (m._node_id("requirement", r) or "") in sink_requirements
            ]),
            "tasks_with_semantic_refs": len([
                t for t in tasks
                if serial_trace.get(t["task_id"], {}).get("requirements")
                or t.get("semantic_refs")
            ]),
            "acceptance_with_semantic_origin": len(
                [item for item in acceptance if item["acceptance_id"] in acceptance_origins]
            ),
            "overlays_with_semantic_origin": len(overlay_nodes),
            "contracts_with_semantic_origin": len(contract_nodes),
            "orphan_requirements": len(orphan),
            "unresolved_requirements": len(unresolved),
        },
        "problems": problems,
    }


def _declared_constraints(edges, tasks, problems):
    overlay_nodes: dict[str, dict[str, Any]] = {}
    contract_nodes: dict[str, dict[str, Any]] = {}
    derived_edge_keys = {
        (
            str(edge.get("source_type") or ""),
            str(edge.get("source_id") or ""),
            str(edge.get("target_type") or ""),
            str(edge.get("target_id") or ""),
            str(edge.get("relation") or ""),
        )
        for edge in edges if isinstance(edge, dict)
    }
    for task in tasks:
        task_id = str(task.get("task_id") or "")
        for field, target_type, node_map in (
            ("overlay_requirement_refs", "overlay", overlay_nodes),
            ("contract_requirement_refs", "contract", contract_nodes),
        ):
            mapping = task.get(field)
            if not isinstance(mapping, dict):
                continue
            for target_id, refs in mapping.items():
                target = str(target_id or "").strip()
                if not target:
                    continue
                node_map.setdefault(target, {"id": target, "path": target})
                if not isinstance(refs, list):
                    problems.append({"kind": f"invalid_{target_type}_requirement_refs", "task_id": task_id, "target_id": target})
                    continue
                for rid in refs:
                    requirement_id = str(rid)
                    key = ("requirement", requirement_id, target_type, target, "constrained_by")
                    if key not in derived_edge_keys:
                        edges.append({
                            "source_type": "requirement",
                            "source_id": requirement_id,
                            "target_type": target_type,
                            "target_id": target,
                            "relation": "constrained_by",
                        })
                        derived_edge_keys.add(key)
    return overlay_nodes, contract_nodes



def _validate_view_references(m, source_blocks, requirements, capabilities, tasks, problems):
    block_ids = {node_id for row in source_blocks if (node_id := m._node_id("source_block", row))}
    requirement_ids = {node_id for row in requirements if (node_id := m._node_id("requirement", row))}
    capability_ids = {node_id for row in capabilities if (node_id := m._node_id("capability", row))}
    for kind, rows in (("source_block", source_blocks), ("requirement", requirements),
                       ("capability", capabilities)):
        ids = [m._node_id(kind, row) for row in rows]
        if any(value is None for value in ids):
            problems.append({"kind": "missing_node_id", "node_type": kind})
        duplicates = sorted({value for value in ids if value is not None and ids.count(value) > 1})
        for value in duplicates:
            problems.append({"kind": "duplicate_node_id", "node_type": kind, "id": value})

    for row in requirements:
        rid = m._node_id("requirement", row)
        refs = row.get("source_block_ids", [])
        if not isinstance(refs, list):
            problems.append({"kind": "invalid_source_block_refs", "requirement_id": rid})
            continue
        for ref in refs:
            if str(ref) not in block_ids:
                problems.append({"kind": "missing_source_block_ref",
                                 "requirement_id": rid, "source_block_id": str(ref)})
    for row in capabilities:
        cid = m._node_id("capability", row)
        refs = row.get("requirement_ids", row.get("covers", []))
        if not isinstance(refs, list):
            problems.append({"kind": "invalid_capability_requirement_refs",
                             "capability_id": cid})
            continue
        for ref in refs:
            if str(ref) not in requirement_ids:
                problems.append({"kind": "missing_requirement_ref",
                                 "capability_id": cid, "requirement_id": str(ref)})

    for row in tasks:
        task_id = row["task_id"]
        semantic_refs = row.get("semantic_refs", [])
        capability_refs = row.get("capability_refs", [])
        if isinstance(semantic_refs, list):
            for ref in semantic_refs:
                if str(ref) not in requirement_ids:
                    problems.append({"kind": "invalid_task_semantic_ref",
                                     "task_id": task_id, "requirement_id": str(ref)})
        elif semantic_refs:
            problems.append({"kind": "invalid_task_semantic_refs_shape", "task_id": task_id})
        if isinstance(capability_refs, list):
            for ref in capability_refs:
                if str(ref) not in capability_ids:
                    problems.append({"kind": "invalid_task_capability_ref",
                                     "task_id": task_id, "capability_id": str(ref)})
        elif capability_refs:
            problems.append({"kind": "invalid_task_capability_refs_shape", "task_id": task_id})



def _trace_view(m, tasks, acceptance, edges, requirements, capabilities, problems):
    task_ids = {row["task_id"] for row in tasks}
    acceptance_ids = {
        node_id for row in acceptance
        if (node_id := m._node_id("acceptance", row))
    }
    task_trace: dict[str, dict[str, set[str]]] = {
        task_id: {"requirements": set(), "capabilities": set(),
                  "source_blocks": set(), "acceptance": set()}
        for task_id in task_ids
    }
    for row in acceptance:
        task_id = str(row.get("task_id", ""))
        acceptance_id = m._node_id("acceptance", row)
        if task_id in task_trace and acceptance_id:
            task_trace[task_id]["acceptance"].add(acceptance_id)
    sink_requirements: set[str] = set()
    acceptance_origins: set[str] = set()
    capability_sinks: set[str] = set()
    for edge in edges:
        left_kind, left_id = m._edge_endpoint(edge, "source")
        right_kind, right_id = m._edge_endpoint(edge, "target")
        if (left_kind or "").casefold() == "capability" and left_id and (
            (right_kind or "").casefold() in {"task", "global_constraint", "quality_gate", "adr"}
        ):
            capability_sinks.add(left_id)

    for edge in edges:
        left_kind, left_id = m._edge_endpoint(edge, "source")
        right_kind, right_id = m._edge_endpoint(edge, "target")
        if not left_id or not right_id:
            problems.append({"kind": "invalid_edge", "edge": edge})
            continue
        normalized = {(left_kind or "").casefold(): left_id,
                      (right_kind or "").casefold(): right_id}
        req = normalized.get("requirement") or normalized.get("semantic_requirement")
        task = normalized.get("task")
        cap = normalized.get("capability")
        acc = normalized.get("acceptance")
        block = normalized.get("source_block")
        if req and (
            task
            or ((right_kind or "").casefold() in {"global_constraint", "quality_gate", "adr", "deferred", "exclusion"})
            or (cap and cap in capability_sinks)
        ):
            sink_requirements.add(req)
        if acc and req:
            acceptance_origins.add(acc)
            if acc in acceptance_ids:
                for row in acceptance:
                    if m._node_id("acceptance", row) == acc:
                        row["topology_origin"] = "mapped"
                        break
        if task and task in task_trace:
            if req:
                task_trace[task]["requirements"].add(req)
            if cap:
                task_trace[task]["capabilities"].add(cap)
            if block:
                task_trace[task]["source_blocks"].add(block)
            if acc:
                task_trace[task]["acceptance"].add(acc)
    _propagate_task_trace(m, task_trace, requirements, capabilities)
    return task_trace, sink_requirements, acceptance_origins


def _propagate_task_trace(m, task_trace, requirements, capabilities):
    req_by_id = {m._node_id("requirement", row): row for row in requirements}
    cap_by_id = {m._node_id("capability", row): row for row in capabilities}
    for task_id, trace in task_trace.items():
        for rid in list(trace["requirements"]):
            row = req_by_id.get(rid) or {}
            trace["source_blocks"].update(str(x) for x in row.get("source_block_ids", []) if x is not None)
            trace["capabilities"].update(str(x) for x in row.get("capability_ids", []) if x is not None)
        for cid in list(trace["capabilities"]):
            row = cap_by_id.get(cid) or {}
            refs = row.get("requirement_ids", row.get("covers", []))
            for rid in refs if isinstance(refs, list) else []:
                trace["requirements"].add(str(rid))
                req = req_by_id.get(str(rid)) or {}
                trace["source_blocks"].update(
                    str(x) for x in req.get("source_block_ids", []) if x is not None
                )



def _project_requirements(m, requirements, sink_requirements):
    delivery = [
        row for row in requirements
        if row.get("delivery_relevant", True) is True
        and str(row.get("status", "active")).casefold() == "active"
    ]
    unresolved = [
        row for row in requirements
        if str(row.get("status", "")).casefold() == "unresolved"
        or str(row.get("disposition", "")).casefold() == "unresolved"
    ]
    orphan = [
        row for row in delivery
        if (m._node_id("requirement", row) or "") not in sink_requirements
        and str(row.get("sink_policy", "")).casefold()
        not in {"deferred", "excluded", "out_of_scope"}
    ]
    orphan_ids = {
        m._node_id("requirement", row) for row in orphan
        if m._node_id("requirement", row)
    }
    unresolved_ids = {
        m._node_id("requirement", row) for row in unresolved
        if m._node_id("requirement", row)
    }
    requirement_view: list[dict[str, Any]] = []
    for row in requirements:
        projected = dict(row)
        rid = m._node_id("requirement", row)
        states: list[str] = []
        if rid in orphan_ids:
            states.append("orphan")
        if rid in unresolved_ids:
            states.append("unresolved")
        projected["topology_states"] = states
        projected["sink_resolved"] = rid not in orphan_ids
        requirement_view.append(projected)
    return delivery, unresolved, orphan, requirement_view



def _verify_main_revision(identity, manifest, problems):
    source_revision = manifest.get("source_revision")
    repository_revision = manifest.get("repository_revision")
    revision = identity.get("revision")
    fresh = True
    if (identity.get("kind") == "main" and identity.get("authority_ref") == "refs/heads/main"
            and repository_revision and revision and repository_revision != revision):
        fresh = False
        problems.append({"kind": "repository_revision_mismatch",
                         "manifest_revision": repository_revision,
                         "identity_revision": revision})
    return source_revision, fresh



def _resolve_view_closures(
    m, tasks, task_details, formal_edges, source_blocks, requirements, capabilities, acceptance, problems,
):
    relation_closures: dict[str, dict[str, Any]] = {}
    resolver_tasks = list(tasks)
    known_task_ids = {str(row.get("task_id")) for row in resolver_tasks}
    for edge in formal_edges if not task_details else []:
        for side in ("source", "target"):
            edge_kind, edge_id = m._edge_endpoint(edge, side)
            if (edge_kind or "").casefold() == "task" and edge_id not in known_task_ids:
                resolver_tasks.append({"task_id": edge_id})
                known_task_ids.add(edge_id)
    for capability in capabilities:
        capability_id = m._node_id("capability", capability)
        if not capability_id:
            continue
        closure = m.resolve_relation_closure(
            source_blocks=source_blocks, requirements=requirements,
            capabilities=capabilities, edges=formal_edges, tasks=resolver_tasks,
            acceptance=acceptance, traversal_rules=m.CAPABILITY_EVIDENCE_RELATIONS,
            seed_nodes=[("capability", capability_id)],
            allowed_node_types={"capability", "requirement", "source_block", "task"},
        )
        relation_closures[capability_id] = closure
        for problem in closure["problems"]:
            problems.append({"kind": "relation_closure_problem",
                             "capability_id": capability_id, **problem})
    return relation_closures
