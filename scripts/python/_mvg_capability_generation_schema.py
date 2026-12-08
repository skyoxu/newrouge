"""Validate prepared topology and build Capability append schemas."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _topology_artifact_sha(m, path: Path) -> str:
    """Match the topology validator's newline-independent JSON identity."""
    from _planning_skill_common import normalized_file_sha
    return normalized_file_sha(path)


def _validate_topology_binding(m, prepared: Path, *, scope: dict[str, Any]) -> tuple[dict[str, Any], set[tuple[str, str]]]:
    """Validate the complete frozen topology authority before deriving a closure."""
    from _semantic_topology import CAPABILITY_EVIDENCE_RELATIONS, resolve_relation_closure

    manifest_path = prepared / "topology-manifest.v1.json"
    edges_path = prepared / "topology-edges.v1.json"
    if manifest_path.is_file() != edges_path.is_file():
        raise ValueError("mvg_topology_artifacts_partial")
    # Historical callers may build a scope-only context without selecting a
    # Capability.  Preserve that read-only context path; topology is only a
    # base closure when an explicit Capability seed is available.
    if not str(scope.get("capability_id") or "").strip():
        return ({"available": False, "status": "legacy_unmapped",
                 "resolver_revision": "registered-edge-closure.v1",
                 "reason": "Capability seed is not present in scope",
                 "nodes": [], "edges": [], "seed_nodes": [], "problems": []}, set())
    if not (manifest_path.is_file() and edges_path.is_file()):
        return ({"available": False, "status": "legacy_unmapped",
                 "resolver_revision": "registered-edge-closure.v1",
                 "reason": "topology artifacts are not present in prepared inputs",
                 "nodes": [], "edges": [], "seed_nodes": [], "problems": []}, set())

    manifest = m.load_json(manifest_path, {})
    bindings = manifest.get("artifacts") if isinstance(manifest, dict) else None
    if not isinstance(bindings, dict):
        raise ValueError("mvg_topology_manifest_artifacts_missing")
    for artifact_path, prepared_name in m._TOPOLOGY_ARTIFACT_PREPARED_PATHS.items():
        path = prepared / prepared_name
        expected = bindings.get(artifact_path)
        if not path.is_file() or not isinstance(expected, str):
            raise ValueError("mvg_topology_artifact_binding_missing:" + artifact_path)
        actual = m._topology_artifact_sha(path)
        if expected != actual:
            raise ValueError("mvg_topology_artifact_hash_mismatch:" + artifact_path)

    source_manifest = m.load_json(prepared / "source-manifest.v1.json", {})
    source_revision = manifest.get("source_revision")
    if not isinstance(source_revision, str) or not source_revision:
        raise ValueError("mvg_topology_source_revision_missing")
    if source_manifest.get("source_revision") != source_revision:
        raise ValueError("mvg_topology_source_manifest_revision_mismatch")
    if manifest.get("source_manifest_sha256") != source_manifest.get("manifest_sha256"):
        raise ValueError("mvg_topology_source_manifest_hash_mismatch")

    documents = {
        "source_blocks": m.load_json(prepared / "source-blocks.v1.json", {}),
        "requirements": m.load_json(prepared / "semantic-requirements.v1.json", {}),
        "capabilities": m.load_json(prepared / "capabilities.v1.json", {}),
        "edges": m.load_json(edges_path, {}),
    }
    for name, document in documents.items():
        if name != "edges" and document.get("source_revision") != source_revision:
            raise ValueError("mvg_topology_artifact_revision_mismatch:" + name)
    if documents["edges"].get("source_revision") != source_revision:
        raise ValueError("mvg_topology_artifact_revision_mismatch:edges")

    task_master_doc = m.load_json(prepared / "task-master.json", {})
    from _capability_input_integrity import task_master_rows, task_master_identity
    capabilities_doc = documents["capabilities"]
    closure = resolve_relation_closure(
        source_blocks=documents["source_blocks"], requirements=documents["requirements"],
        capabilities=capabilities_doc, edges=documents["edges"],
        tasks=task_master_rows(task_master_doc),
        seed_nodes=[("capability", str(scope.get("capability_id") or ""))],
        allowed_node_types={"capability", "requirement", "source_block", "task"},
        traversal_rules=CAPABILITY_EVIDENCE_RELATIONS,
    )
    if closure["problems"]:
        raise ValueError("mvg_topology_closure_invalid:" + m.canonical_sha(closure["problems"]))
    closure.update({"available": True, "status": "fresh",
                    "manifest_sha256": m._topology_artifact_sha(manifest_path),
                    "edges_sha256": m._topology_artifact_sha(edges_path),
                    "source_revision": source_revision})
    return closure, {(row["type"], row["id"]) for row in closure["nodes"]}


def capability_scopes(m, capabilities, semantics, planning_scope, task_statuses=None, *, prepared=None,
                      accepted_requirement_ids=()):
    required = {str(row["requirement_id"]) for row in semantics.get("requirements", [])
                if row.get("status", "active") == "active" and row.get("delivery_relevant", True)}
    if planning_scope is not None:
        required &= set(planning_scope["requirement_ids"])
    trace = m.prepared_trace(prepared) if prepared else {}
    seen = ({row["requirement_id"] for row in trace.get("coverage_table", [])} | set(accepted_requirement_ids)) & required
    scopes = []
    ids = set()
    for cap in capabilities.get("capabilities", []):
        cid = str(cap.get("capability_id") or "")
        if not cid or cid in ids:
            raise ValueError("Capability append requires unique explicit Capability IDs")
        ids.add(cid)
        members = set(cap.get("requirement_ids", [])) & required
        if not members:
            continue
        scopes.append({"capability_id": cid, "capability": m.deepcopy(cap),
                       "requirement_ids": sorted(members), "new_requirement_ids": sorted(members - seen),
                       "accepted_requirement_ids": sorted(seen), "cumulative_requirement_ids": sorted(seen | members)})
        if task_statuses is not None:
            scopes[-1]["task_statuses"] = task_statuses
        seen |= members
    if not scopes or seen != required:
        raise ValueError("capability_append_requirement_membership_incomplete:" + ",".join(sorted(required - seen)))
    return scopes


def seed_proposal(m, state, prepared):
    from _b_route_planning_runtime import enabled, seed
    if enabled(state):
        return seed(state, prepared)
    import plan_mvg as pm
    baseline = m.load_json(prepared / "existing-manifest.json", None)
    from _capability_input_integrity import task_master_rows, task_master_identity
    statuses = {task_master_identity(row): row.get("status", "")
                for row in task_master_rows(m.load_json(prepared / "task-master.json", {}))
                if task_master_identity(row) is not None}
    manifest = m.deepcopy(baseline) if baseline else pm.build_manifest_skeleton(state["run_id"], [], statuses)
    result = {"schema_version": pm.PROPOSAL_SCHEMA, "analysis_identity_sha256": state["analysis_identity_sha256"],
            "planning_status": "ready_for_validation", "manifest_candidate": manifest,
            "coverage_table": [], "entrypoints": [], "tests": m.deepcopy(manifest.get("tests", [])),
            "gaps": [], "manual_obligations": [], "change_reviews": [], "retirement_reviews": [],
            "coverage_review": {}, "notes": []}
    trace = m.prepared_trace(prepared)
    if trace:
        trace = m.project_routes(trace)
        selected = set((state.get("planning_scope") or {}).get("requirement_ids", []))
        previous = {row['requirement_id'] for row in trace.get('coverage_table', [])}
        if selected and previous - selected:
            raise ValueError('existing_planning_trace_authority_outside_scope:' + ','.join(sorted(previous - selected)))
        result["coverage_table"] = m.deepcopy(trace.get("coverage_table", []))
        result[m.FIELD] = m.memberships(trace)
        if m.PROJECTION in trace:
            result[m.PROJECTION] = trace[m.PROJECTION]
        result["entrypoints"] = m.deepcopy(trace.get("entrypoints", []))
    if m.load_json(prepared / 'analysis-index.json', {}).get(m.PROTOCOL_FIELD) == m.PROTOCOL:
        def read_legacy(ref):
            for family in ('sources', 'references'):
                path = prepared / family / ref
                if path.is_file():
                    return path.read_text(encoding='utf-8-sig')
            return None
        projected = m.project_accounting(trace if trace else result, read_text=read_legacy)
        result[m.VERIFICATION] = projected[m.VERIFICATION]
        result[m.EVIDENCE] = projected[m.EVIDENCE]
        result[m.PROTOCOL_FIELD] = m.PROTOCOL
    return result


def _runner_schema_without_patterns(m, value):
    """Remove schema keywords unsupported by the isolated Codex CLI parser."""
    if isinstance(value, dict):
        return {key: m._runner_schema_without_patterns(item)
                for key, item in value.items() if key not in {"pattern", "allOf"}}
    if isinstance(value, list):
        return [m._runner_schema_without_patterns(item) for item in value]
    return value


def append_output_schema(m, state, scope, base, prepared, *, evidence_paths=None):
    import plan_mvg as pm
    planning_scope = state.get("planning_scope")
    refs = sorted({str(path).replace("\\", "/") for path in (evidence_paths or []) if str(path).strip()})
    if evidence_paths is None:
        refs = sorted({path.relative_to(prepared / family).as_posix()
                       for family in ("sources", "references") for path in (prepared / family).rglob("*") if path.is_file()})
    contracts = [ref for ref in refs if ref.startswith("Game.Core/Contracts/") and ref.endswith(".cs")]
    entrypoint_paths = [ref for ref in refs if ref.endswith(".cs") and not ref.startswith((
        "Game.Core.Tests/", "Tests.Godot/", "Game.Core/Contracts/"))]
    test_paths = [ref for ref in refs if ref.startswith(("Game.Core.Tests/", "Tests.Godot/tests/"))
                  and ref.endswith((".cs", ".gd"))]
    # Large path enums make the external CLI reject an otherwise valid schema.
    # The local prepared-evidence gate remains authoritative for exact paths.
    schema_refs = refs if len(refs) <= 40 and sum(len(ref) for ref in refs) <= 12000 else None
    schema_entrypoint_paths = (entrypoint_paths if len(entrypoint_paths) <= 20
                               and sum(len(ref) for ref in entrypoint_paths) <= 6000 else None)
    known_capabilities = [cap["capability_id"] for cap in m.load_json(prepared / "capabilities.v1.json", {}).get("capabilities", [])]
    flows = planning_scope.get("flow_ids") if planning_scope else None
    tests = planning_scope.get("test_ids") if planning_scope else None
    properties = {"schema_version": {"type": "string", "const": m.APPEND_SCHEMA},
                  "analysis_identity_sha256": {"type": "string", "const": state["analysis_identity_sha256"]},
                  "capability_id": {"type": "string", "const": scope["capability_id"]},
                  "base_sha256": {"type": "string", "const": m.canonical_sha(base)}}
    properties[m.FIELD] = m.membership_schema(scope["cumulative_requirement_ids"], flows)
    for section, field in (("flows", "flows"), ("coverage", "coverage_table"),
                           ("entrypoints", "entrypoints"), ("tests", "tests")):
        schema = pm.segment_output_schema(section=section, identity=state["analysis_identity_sha256"],
            scope_id="routing", available_source_paths=None, available_contract_paths=None,
            available_reference_paths=None, allowed_flow_ids=flows, allowed_test_ids=tests,
            allowed_test_paths=(test_paths if len(test_paths) <= 300
                                and sum(len(ref) for ref in test_paths) <= 30000 else None),
            available_entrypoint_paths=None,
            allowed_requirement_ids=scope["cumulative_requirement_ids"],
            allowed_change_ids=flows if flows else None,
            allow_planned_verification=bool((planning_scope or {}).get("allow_planned_verification")))
        if section == "flows":
            # Future cumulative membership is context from the frozen baseline;
            # exclusive new coverage is still bound to this Capability below.
            schema["properties"][field]["items"]["properties"]["requirement_ids"]["items"] = {
                "type": "string", "enum": sorted(set(scope["cumulative_requirement_ids"]) | {
                    rid for flow in base["manifest_candidate"].get("flows", []) for rid in flow.get("requirement_ids", [])})}
        properties[field] = schema["properties"][field]
        if section == "flows":
            properties[field]["items"]["properties"]["capability_refs"]["items"] = {
                "type": "string", "enum": known_capabilities}
        if section == "tests":
            for variant in properties[field]["items"]["anyOf"]:
                if variant["properties"]["kind"].get("const") == "dotnet":
                    variant["properties"]["selector"] = {"type": "string", "pattern": "^[A-Za-z_][A-Za-z0-9_.]+$"}
        if section == "coverage":
            properties[field]["items"]["properties"]["capability_ref"] = {
                "anyOf": [{"type": "string", "const": scope["capability_id"]}, {"type": "null"}]}
            properties[field]["items"]["properties"]["requirement_id"] = (
                {"type": "string", "enum": scope["new_requirement_ids"]} if scope["new_requirement_ids"]
                else {"type": "string", "const": ""})
            properties[field].update(minItems=len(scope["new_requirement_ids"]), maxItems=len(scope["new_requirement_ids"]))
            if m.load_json(prepared / 'analysis-index.json', {}).get(m.PROTOCOL_FIELD) == m.PROTOCOL:
                properties[field]['items']['properties']['disposition']['enum'] = [
                    'flow', 'other_verification', 'deferred', 'source_gap']
            else:
                for key in ('verification_ref', 'authority_ref', 'authority_review'):
                    properties[field]['items']['properties'][key] = {'type': 'null'}
        if section == "entrypoints":
            # Existing verification must be proven from prepared files by the
            # deterministic gate; generation emits only explicit obligations.
            properties[field]["items"]["properties"]["status"] = {"type": "string", "const": "planned"}
        if section == "flows" and "change_reviews" in schema["properties"]:
            properties["change_reviews"] = schema["properties"]["change_reviews"]
    return _complete_schema(m, properties, prepared, scope, flows, tests)


def _complete_schema(m, properties, prepared, scope, flows, tests):
    if "change_reviews" not in properties:
        properties["change_reviews"] = {"type": "array", "items": {
            "type": "object", "properties": {}, "required": [], "additionalProperties": False}, "maxItems": 0}
    properties["gaps"] = {"type": "array", "items": {"type": "string", "minLength": 1}}
    properties["notes"] = {"type": "array", "items": {"type": "string", "minLength": 1}}
    if m.load_json(prepared / 'analysis-index.json', {}).get(m.PROTOCOL_FIELD) == m.PROTOCOL:
        properties.update(m.accounting_schemas(properties['coverage_table']['items'],
            scope['cumulative_requirement_ids'], flows, tests))
        properties[m.VERIFICATION]['items']['properties']['requirement_id'] = m.deepcopy(
            properties['coverage_table']['items']['properties']['requirement_id'])
        properties[m.VERIFICATION].update(minItems=len(scope['new_requirement_ids']), maxItems=len(scope['new_requirement_ids']))
    schema = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    # Regex and cross-field constraints are rechecked by append machine
    # validation and local prepared-evidence gates. Codex CLI rejects these
    # keywords in nested branches before invocation, so keep transport portable.
    return m._runner_schema_without_patterns(schema)
