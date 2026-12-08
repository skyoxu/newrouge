"""Project frozen evidence into scoped model contexts."""

from __future__ import annotations

from pathlib import Path


def review_projection(m, scope, base, proposal):
    if scope.get("unit_kind") == "governed_planning_closure":
        from _b_route_planning_runtime import projection
        return projection(scope, base, proposal)
    """Review every changed flow and every link to an accepted predecessor."""
    prior = {row["id"]: row for row in base["manifest_candidate"].get("flows", [])}
    flows = proposal["manifest_candidate"].get("flows", [])
    ids = {row["id"] for row in flows if row != prior.get(row["id"])
           or set(row.get("requirement_ids", [])) & set(scope["requirement_ids"])}
    if m.FIELD in proposal:
        old_routes = {(row['requirement_id'], row['flow_id']): row for row in m.memberships(base)}
        new_routes = {(row['requirement_id'], row['flow_id']): row for row in m.memberships(proposal)}
        ids.update(pair[1] for pair in set(old_routes) | set(new_routes)
                   if old_routes.get(pair) != new_routes.get(pair))
    for row in m.evidence_rows(proposal):
        if row not in m.evidence_rows(base):
            ids.update(row.get('flow_ids', []))
            ids.update(flow['id'] for flow in flows if row.get('requirement_id') in flow.get('requirement_ids', []))
    entries = proposal.get("entrypoints", [])
    for row in entries:
        if row not in base.get("entrypoints", []):
            ids.update(row.get("flow_ids", []))
    # Shared runtime boundaries are indivisible review objects: include every
    # linked flow, including unchanged predecessors, until the closure stabilizes.
    while True:
        linked = {fid for row in entries if set(row.get("flow_ids", [])) & ids
                  for fid in row.get("flow_ids", [])}
        if m.FIELD in proposal:
            related = {rid for row in flows if row['id'] in ids for rid in row.get('requirement_ids', [])}
            linked |= {row['id'] for row in flows if related.intersection(row.get('requirement_ids', []))}
        if linked <= ids:
            break
        ids |= linked
    affected = [m.deepcopy(row) for row in flows if row["id"] in ids]
    requirements = set(scope["requirement_ids"]) | {
        rid for row in affected for rid in row.get("requirement_ids", [])}
    requirements |= {row['requirement_id'] for row in m.evidence_rows(proposal)
                     if isinstance(row, dict) and row not in m.evidence_rows(base)}
    # Future baseline membership is visible as context, but coverage cannot be
    # claimed before that Capability has passed its own gate.
    requirements &= set(scope["cumulative_requirement_ids"])
    result = m.deepcopy(proposal)
    result["manifest_candidate"]["flows"] = affected
    result["coverage_table"] = [row for row in result["coverage_table"] if row["requirement_id"] in requirements]
    for field in (m.VERIFICATION, m.EVIDENCE):
        if field in result:
            result[field] = [row for row in result[field] if row['requirement_id'] in requirements]
    if m.FIELD in result:
        result[m.FIELD] = [row for row in result[m.FIELD]
                         if row["requirement_id"] in requirements and row["flow_id"] in ids]
    test_ids = {tid for row in affected for tid in row.get("test_ids", [])}
    result["tests"] = [row for row in result.get("tests", []) if row["id"] in test_ids]
    result["manifest_candidate"]["tests"] = m.deepcopy(result["tests"])
    result["entrypoints"] = [row for row in result.get("entrypoints", []) if set(row.get("flow_ids", [])) & ids]
    result["manifest_candidate"].setdefault("coverage", {})["required_flow_ids"] = [row["id"] for row in affected]
    return result, requirements


def _chapter5_model_projection(m, chapter5, evidence):
    """Replace only duplicate fingerprint payloads; keep frozen authority intact."""
    projected = m.deepcopy(chapter5)
    for task in projected.get("tasks", []):
        fingerprint = task.get("input_fingerprint")
        if not isinstance(fingerprint, dict) or "payload" not in fingerprint:
            continue
        source = task.get("readiness", {})
        fingerprint.pop("payload")
        fingerprint["payload_ref"] = {"path": source.get("path"), "sha256": source.get("sha256"),
                                      "json_pointer": "/input_fingerprint/payload"}
    if m.restore_chapter5_projection(projected, evidence) != chapter5:
        raise ValueError("mvg_chapter5_payload_source_roundtrip_mismatch")
    return projected


def complete_scope_context(m, prepared, scope, base, proposal=None, *, scope_schema=None):
    if scope.get("unit_kind") == "governed_planning_closure":
        from _b_route_planning_runtime import complete_context
        return complete_context(prepared, scope, base, proposal)
    """Keep complete frozen proof and conservative, reproducible model evidence."""
    from _mvg_input_envelope import input_identity
    from _mvg_reconciliation_projection import SCOPE_SCHEMA, LEGACY_SCOPE_SCHEMA
    from _mvg_inspection_scope import SCOPED_SCHEMAS, TOPOLOGY_SCOPE_SCHEMA
    scope_schema = TOPOLOGY_SCOPE_SCHEMA if scope_schema is None else scope_schema
    if scope_schema not in SCOPED_SCHEMAS | {SCOPE_SCHEMA, LEGACY_SCOPE_SCHEMA}:
        raise ValueError("mvg_evidence_scope_schema_invalid")
    semantics = m.load_json(prepared / "semantic-requirements.v1.json", {})
    rids = set(scope["requirement_ids"])
    affected, required = m.review_projection(scope, base, proposal or base)
    rids |= required
    rids |= {rid for flow in affected["manifest_candidate"]["flows"] for rid in flow.get("requirement_ids", [])}
    topology_closure, topology_nodes = ({}, set())
    if scope_schema == TOPOLOGY_SCOPE_SCHEMA:
        topology_closure, topology_nodes = m._validate_topology_binding(prepared, scope=scope)
    rids |= {node_id for kind, node_id in topology_nodes if kind == "requirement"}
    requirements = [row for row in semantics["requirements"] if row["requirement_id"] in rids]
    tids, views, tasks = _scope_tasks(m, prepared, affected, rids, topology_closure)
    block_ids = set(scope["capability"].get("source_block_ids", [])) | {
        block for row in requirements for block in row.get("source_block_ids", [])}
    block_ids |= {node_id for kind, node_id in topology_nodes if kind == "source_block"}
    ledger = m.load_json(prepared / "source-blocks.v1.json", {})
    blocks = [row for row in ledger.get("blocks", []) if row.get("block_id") in block_ids]
    if block_ids - {row.get("block_id") for row in blocks}:
        raise ValueError("capability_append_source_blocks_missing")
    envelope = m.load_json(prepared / "analysis-index.json", {}).get("input_envelope", {})
    inventory = {row["path"]: row for row in envelope.get("inventory", [])}
    bind, dependencies, necessary = _scope_dependencies(m, inventory, affected, tasks, views, blocks)
    chapter5 = _scope_chapter5(m, prepared, envelope, tasks, tids, bind)
    evidence = _scope_evidence(m, prepared, dependencies, necessary, inventory,
                               scope_schema in SCOPED_SCHEMAS | {SCOPE_SCHEMA}, rids, tids, block_ids, scope)
    selection = {"global_task_ids": [str(row["task_id"]) for row in envelope["chapter5"].get("tasks", [])],
        "model_task_ids": [str(row["task_id"]) for row in chapter5["tasks"]],
        "global_inventory_sha256": m.canonical_sha(envelope.get("inventory", [])),
        "global_inventory_count": len(inventory), "requirement_ids": sorted(rids),
        "sources": [{"path": ref, "selected": ref in dependencies,
            "reason": ",".join(sorted(dependencies[ref])) if ref in dependencies else "outside_model_dependency_scope"}
            for ref in sorted(set(inventory) | set(dependencies))]}
    if scope_schema == TOPOLOGY_SCOPE_SCHEMA:
        selection["topology_base_closure"] = {
            "status": topology_closure["status"],
            "resolver_revision": topology_closure["resolver_revision"],
            "node_count": len(topology_closure["nodes"]),
            "edge_count": len(topology_closure["edges"]),
            "manifest_sha256": topology_closure.get("manifest_sha256"),
            "edges_sha256": topology_closure.get("edges_sha256"),
        }
    if scope_schema in SCOPED_SCHEMAS | {SCOPE_SCHEMA}:
        evidence_hashes = {row["path"]: row.get("sha256") for row in evidence}
        for row in selection["sources"]:
            row["sha256"] = inventory.get(row["path"], {}).get("sha256") or evidence_hashes.get(row["path"])
    context = {"input_identity": input_identity(prepared),
            "evidence_scope_schema": scope_schema,
            "chapter5": m._chapter5_model_projection(chapter5, evidence), "evidence_selection": selection,
            "scope": scope, "requirements": requirements, "source_blocks": blocks,
            "task_views": views, "task_master": tasks, "evidence": evidence,
            "capabilities": m.load_json(prepared / "capabilities.v1.json", {}),
            "available_reference_paths": sorted({p.relative_to(prepared / family).as_posix()
                for family in ("sources", "references") for p in (prepared / family).rglob("*") if p.is_file()})}
    if scope_schema == TOPOLOGY_SCOPE_SCHEMA:
        context["topology_base_closure"] = topology_closure
    return context


def _legacy_complete_scope_context(m, prepared, scope, base, proposal=None):
    """Rebuild the pre-scoped full-repository projection for historical proofs.

    This deliberately mirrors the frozen baseline behavior, including task-id
    comparisons and ``Path.read_text`` newline normalization.  It is only a
    recovery reader; new requests always use :func:`complete_scope_context`.
    """
    import plan_mvg as pm
    from _mvg_input_envelope import input_identity, _reference_path
    semantics = m.load_json(prepared / "semantic-requirements.v1.json", {})
    rids = set(scope["requirement_ids"])
    affected, required = m.review_projection(scope, base, proposal or base)
    rids |= required
    rids |= {rid for flow in affected["manifest_candidate"]["flows"]
             for rid in flow.get("requirement_ids", [])}
    requirements = [row for row in semantics["requirements"] if row["requirement_id"] in rids]
    owners = {tid for flow in affected["manifest_candidate"]["flows"] for tid in flow.get("task_ids", [])}
    owners |= {row.get("owner_task") for row in affected.get("entrypoints", []) + affected.get("tests", [])
               if row.get("owner_task") is not None}
    views = [{**row, "_source_view": name}
             for name in ("tasks_back.json", "tasks_gameplay.json")
             for row in m.load_json(prepared / "task-views" / name, [])
             if set(row.get("semantic_refs", row.get("requirement_ids", []))) & rids
             or row.get("taskmaster_id") in owners]
    tids = {row.get("taskmaster_id") for row in views} | owners
    from _capability_input_integrity import task_master_rows, task_master_identity
    tasks = [row for row in task_master_rows(m.load_json(prepared / "task-master.json", {}))
             if task_master_identity(row) in {str(value) for value in tids}]
    block_ids = set(scope["capability"].get("source_block_ids", [])) | {
        block for row in requirements for block in row.get("source_block_ids", [])}
    ledger = m.load_json(prepared / "source-blocks.v1.json", {})
    blocks = [row for row in ledger.get("blocks", []) if row.get("block_id") in block_ids]
    if block_ids - {row.get("block_id") for row in blocks}:
        raise ValueError("capability_append_source_blocks_missing")
    dependencies = pm._review_reference_paths(affected)
    dependencies |= {row["source_ref"].split("#", 1)[0] for row in m.evidence_rows(affected)
                     if isinstance(row, dict) and isinstance(row.get("source_ref"), str)}
    for family in ("coverage_table", "change_reviews", "retirement_reviews"):
        for row in affected.get(family, []):
            for field in ("authority_ref", "verification_ref"):
                if row.get(field):
                    dependencies.add(str(row[field]).split("#", 1)[0])
    dependencies |= {_reference_path(ref) for row in views
                     for field in ("overlay_refs", "contractRefs", "test_refs", "source_refs")
                     for ref in row.get(field, [])}
    envelope = m.load_json(prepared / "analysis-index.json", {}).get("input_envelope", {})
    dependencies |= {row["path"] for row in envelope.get("inventory", [])
                     if row["required"] and row.get("prepared_path", "").startswith(("sources/", "references/"))}
    evidence = []
    for ref in sorted(dependencies):
        path = pm._prepared_reference(prepared, ref)
        if path is not None and path.is_file():
            evidence.append({"path": ref, "sha256": m.file_sha(path),
                             "text": path.read_text(encoding="utf-8")})
        else:
            evidence.append({"path": ref, "status": "not_prepared"})
    return {"input_identity": input_identity(prepared),
            "chapter5": m.deepcopy(envelope["chapter5"]), "scope": scope,
            "requirements": requirements, "source_blocks": blocks, "task_views": views,
            "task_master": tasks, "evidence": evidence,
            "capabilities": m.load_json(prepared / "capabilities.v1.json", {}),
            "available_reference_paths": sorted({p.relative_to(prepared / family).as_posix()
                for family in ("sources", "references")
                for p in (prepared / family).rglob("*") if p.is_file()})}


def evidence_scope_errors(m, prepared, scope, base, proposal, context):
    """Recompute source selection from frozen authority before trusting admission."""
    try:
        # New scoped contexts carry an explicit schema marker.  Missing
        # selection in such a context is deletion/tampering, never a legacy
        # format, and must fail closed.
        from _mvg_reconciliation_projection import SCOPE_SCHEMA, LEGACY_SCOPE_SCHEMA
        from _mvg_inspection_scope import SCOPED_SCHEMAS
        if context.get("evidence_scope_schema") in SCOPED_SCHEMAS | {SCOPE_SCHEMA, LEGACY_SCOPE_SCHEMA}:
            if "evidence_selection" not in context:
                return ["evidence_transport_scope_selection_missing"]
            expected = m.complete_scope_context(prepared, scope, base, proposal,
                scope_schema=context["evidence_scope_schema"])
        elif "evidence_selection" not in context:
            # Historical proofs predate scoped selection. Rebuild their exact
            # full-repository projection from frozen prepared inputs.
            expected = m._legacy_complete_scope_context(prepared, scope, base, proposal)
        else:
            return ["evidence_transport_scope_schema_invalid"]
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return ["evidence_transport_scope_invalid:" + str(exc)]
    fields = ("input_identity", "chapter5", "scope", "requirements", "source_blocks",
              "task_views", "task_master", "evidence", "capabilities", "available_reference_paths")
    if "evidence_selection" in expected:
        fields = ("evidence_scope_schema", "evidence_selection") + fields
    if "topology_base_closure" in expected:
        fields += ("topology_base_closure",)
    # Only runtime review bindings may accompany the reconstructed scope.
    # Reject unknown/new fields in an alleged legacy context as well.
    if set(context) - set(expected) - {"accepted_proposal", "proposal", "reopen_context"}:
        return ["evidence_transport_scope_changed"]
    if any(context.get(field) != expected[field] for field in fields):
        return ["evidence_transport_scope_changed"]
    return []


def _scope_tasks(m, prepared, affected, rids, topology_closure):
    import plan_mvg as pm
    owners = {str(tid) for tid in pm._review_task_ids(affected)}
    owners |= {str(row["owner_task"]) for row in affected.get("tests", []) if row.get("owner_task") is not None}
    # Taskmaster's master file is the status authority.  Views are retained
    # as evidence, but inactive/orphaned rows must never become effective MVG
    # context even when they still carry old semantic references.
    from _capability_input_integrity import _load_master_task_statuses, _task_view_is_active
    master_statuses = _load_master_task_statuses(prepared)
    all_views = [{**row, "_source_view": name}
             for name in ("tasks_back.json", "tasks_gameplay.json")
             for row in m.load_json(prepared / "task-views" / name, [])
             if _task_view_is_active(row, master_statuses)]
    tids = owners | {str(row["taskmaster_id"]) for row in all_views
                    if set(row.get("semantic_refs", row.get("requirement_ids", []))) & rids}
    task_master_payload = m.load_json(prepared / "task-master.json", {})
    from _capability_input_integrity import task_master_rows as canonical_task_master_rows, task_master_identity
    task_master_rows = [row for row in canonical_task_master_rows(task_master_payload)
                        if _task_view_is_active(row, master_statuses)]
    if topology_closure.get("available"):
        for edge in topology_closure["edges"]:
            if edge["target_type"] == "task" and edge["source_type"] in {"capability", "requirement"}:
                tids.add(edge["target_id"])
    views = [row for row in all_views if str(row.get("taskmaster_id")) in tids]
    tasks = [row for row in task_master_rows
             if task_master_identity(row) in tids]
    return tids, views, tasks


def _scope_dependencies(m, inventory, affected, tasks, views, blocks):
    import plan_mvg as pm
    from _capability_input_integrity import task_master_identity
    from _mvg_input_envelope import _reference_path, _acceptance_refs, _looks_like_path
    dependencies, necessary = {}, set()
    def bind(value, reason, *, required=True):
        ref = _reference_path(value)
        if not ref:
            return
        if ref.startswith("ADR-") and not _looks_like_path(ref):
            matches = [path for path in inventory if Path(path).name.startswith(ref + "-")]
            if len(matches) != 1:
                raise ValueError("mvg_model_required_authority_unresolved:" + ref)
            ref = matches[0]
        if not _looks_like_path(ref) and inventory.get(ref, {}).get("classification") not in {"file", "planned", "context"}:
            return
        dependencies.setdefault(ref, set()).add(reason)
        if required and inventory.get(ref, {}).get("classification") != "planned":
            necessary.add(ref)
    for ref in pm._review_reference_paths(affected):
        bind(ref, "affected_proposal", required=not ref.startswith(("Game.Core.Tests/", "Tests.Godot/")))
    for row in affected.get("tests", []):
        bind(row.get("path"), "affected_test", required=row.get("state") != "planned")
    for row in affected.get("entrypoints", []):
        bind(row.get("path"), "affected_entrypoint", required=row.get("status") == "existing_verified")
    for row in m.evidence_rows(affected):
        if isinstance(row, dict):
            bind(row.get("source_ref"), "requirement_evidence")
    for family in ("coverage_table", "change_reviews", "retirement_reviews"):
        for row in affected.get(family, []):
            for field in ("authority_ref", "verification_ref"):
                if row.get(field):
                    bind(row[field], "affected_" + field)
    statuses = {task_master_identity(row): str(row.get("status", "")).lower()
                for row in tasks if task_master_identity(row) is not None}
    for row in views:
        for field in ("overlay_refs", "contractRefs", "test_refs", "source_refs", "adr_refs"):
            for ref in row.get(field, []):
                bind(ref, "task_" + field, required=field != "test_refs" or statuses.get(str(row["taskmaster_id"])) == "done")
        for acceptance in row.get("acceptance", []):
            if "Refs:" in str(acceptance):
                for ref in _acceptance_refs(acceptance):
                    test = _reference_path(ref).startswith(("Game.Core.Tests/", "Tests.Godot/"))
                    bind(ref, "task_acceptance", required=not test or statuses.get(str(row["taskmaster_id"])) == "done")
    for block in blocks:
        bind(block.get("source_path"), "requirement_source_block")
    return bind, dependencies, necessary


def _scope_chapter5(m, prepared, envelope, tasks, tids, bind):
    import plan_mvg as pm
    from _capability_input_integrity import task_master_identity
    chapter5 = m.deepcopy(envelope["chapter5"])
    task_ids = {task_master_identity(row) for row in tasks if task_master_identity(row) is not None}
    if chapter5.get("formal_ready") is True and tids - task_ids:
        raise ValueError("mvg_model_required_task_master_missing:" + ",".join(sorted(tids - task_ids)))
    chapter5["tasks"] = [row for row in chapter5.get("tasks", []) if str(row["task_id"]) in tids]
    if chapter5.get("formal_ready") is True and tids - {str(row["task_id"]) for row in chapter5["tasks"]}:
        raise ValueError("mvg_model_required_task_readiness_missing:" + ",".join(sorted(tids - {str(row["task_id"]) for row in chapter5["tasks"]})))
    for task in chapter5["tasks"]:
        for kind in ("readiness", "reconciliation"):
            descriptor = task.get(kind, {})
            bind(descriptor.get("path"), "selected_chapter5_" + kind, required=chapter5.get("formal_ready") is True)
        ref = task.get("reconciliation", {}).get("path")
        source = pm._prepared_reference(prepared, ref)
        if source is None:
            if chapter5.get("formal_ready") is True:
                raise ValueError("mvg_model_required_evidence_missing:" + str(ref))
            continue
        if m.file_sha(source) != task["reconciliation"].get("sha256"):
            raise ValueError("mvg_model_required_evidence_hash_mismatch:" + str(ref))
        reconciliation = m.load_json(source, {})
        source_scope = reconciliation.get("source_scope") or []
        for source_row in source_scope if isinstance(source_scope, list) else [source_scope]:
            bind(source_row.get("path"), "chapter5_source_scope")
        for family in ("overlays", "contracts", "adrs"):
            for authority in (reconciliation.get("authority_scope") or {}).get(family, []):
                bind(authority.get("path") or authority.get("ref"), "chapter5_authority_" + family)
    for row in envelope.get("inventory", []):
        if "explicit_evidence" in row.get("roles", []):
            bind(row["path"], "explicit_evidence")
    return chapter5


def _scope_evidence(m, prepared, dependencies, necessary, inventory, project, rids, tids, block_ids, scope):
    import plan_mvg as pm
    from _mvg_reconciliation_projection import project_source
    evidence = []
    for ref in sorted(dependencies):
        path = pm._prepared_reference(prepared, ref)
        # Source-document blocks above carry the design evidence. Other named
        # references retain their complete text or explicitly show absence.
        if path is not None and path.is_file():
            if ref in inventory and inventory[ref].get("sha256") not in (None, m.file_sha(path)):
                raise ValueError("mvg_model_required_evidence_hash_mismatch:" + ref)
            with path.open(encoding="utf-8", newline="") as source:
                evidence.append({"path": ref, "sha256": m.file_sha(path), "text": source.read()})
            # Explicit/claimed file references require the complete document.
            # Narrow only reconciliation selected as readiness context alone.
            if (project and "selected_chapter5_reconciliation" in dependencies[ref]
                    and dependencies[ref] == {"selected_chapter5_reconciliation"}):
                evidence[-1] = project_source(evidence[-1], requirement_ids=rids,
                    task_ids=tids, source_block_ids=block_ids,
                    capability_ids=[scope.get("capability_id", "")])
        else:
            if ref in necessary:
                raise ValueError("mvg_model_required_evidence_missing:" + ref)
            evidence.append({"path": ref, "status": "not_prepared"})
    return evidence
