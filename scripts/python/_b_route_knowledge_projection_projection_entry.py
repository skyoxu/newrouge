"""Knowledge projection projection entry."""

from __future__ import annotations

from _b_route_knowledge_projection_projection_state import KnowledgeProjection
from pathlib import Path
from typing import Any


def _observe_knowledge_authority_and_evidence(_owner, state):
    state.reader, state.provenance, state.warnings, state.identity = _owner._bind_provenance(state.root, state.mode)
    logs_reader = _owner._WorkspaceReader(state.root, record=False)
    state.ctx = _owner._Context(state.root, state.mode, state.reader, logs_reader)

    state.chain = _owner._load_catalog_chain(state.ctx, state.filters["scope_id"])
    committed_ops_set: set[tuple[str, str]] = set()
    for rec_path, rec in state.ctx.records.items():
        if rec.get("kind") == "commit" and rec.get("status") == "valid":
            rcpt_doc = state.ctx.values.get(rec_path)
            if isinstance(rcpt_doc, dict):
                op_id = _owner._id(rcpt_doc.get("operation_id"))
                op_dg = _owner._id(rcpt_doc.get("operation_digest"))
                if op_id and op_dg:
                    committed_ops_set.add((op_id, op_dg))
    state.pending = _owner._pending_operations(state.ctx, committed_ops=frozenset(committed_ops_set))
    state.recovery, state.clears = _owner._local_recovery(state.ctx)
    state.reopen = _owner._reopen_markers(state.ctx)
    state.progress = _owner._planning_progress(state.ctx, state.recovery)
    state.backlinks = _owner._runtime_backlinks(state.ctx)
    state.built = _owner._build_layers(state.ctx, state.chain, state.provenance, state.backlinks)
    state.layers = state.built["layers"]
    state.governed_tasks = sorted({n["id"] for n in state.layers["tasks"] if n.get("governed")}
                            | ({state.filters["task_id"]} if state.filters["task_id"] in state.built["task_index"] else set()))
    state.durable = _owner._durable_signals(state.ctx, state.governed_tasks)
    state.revocations = _owner._apply_revocations(state.ctx, state.built, state.chain, state.reopen, state.durable, state.filters["task_id"])


def _observe_targeted_knowledge_projection(_owner, state):
    state.topology_present = any(state.ctx.exists_any(path) for path in
                           (_owner.SOURCE_BLOCKS_PATH, _owner.CAPABILITIES_PATH) + _owner.REQUIREMENT_PATHS)
    state.found = True
    for kind, key in (("flow", "flow_id"), ("capability", "capability_id"), ("task", "task_id")):
        if state.filters[key] is not None:
            layer = {"flow": "flows", "capability": "capabilities", "task": "tasks"}[kind]
            state.found = state.found and any(node["id"] == state.filters[key] for node in state.layers[layer])
    if state.filters["scope_id"] is not None and state.chain.get("scope_found") is False:
        state.found = False
    state.legacy = not state.chain["present"] and not state.pending and not state.topology_present
    state.roots = [] if state.legacy and not any(state.filters.values()) else _owner._impact_roots(state.chain, state.built, state.filters)
    state.impact = _owner._impact(state.ctx, state.identity, state.provenance, state.roots, state.compute_impact)
    state.knowledge_boundary = _owner._knowledge_boundary(state.ctx)
    state.ctx.flush_unsafe()

    def targeted(issue: dict[str, Any]) -> bool:
        subject = issue.get("subject")
        if subject is None:
            return True
        if subject.get("kind") == "task" and state.filters["task_id"] is not None:
            return subject.get("id") == state.filters["task_id"]
        return subject.get("kind") not in ("local_job", "local_registry", "runtime_receipt", "runtime_summary",
                                           "runtime_index", "manifest")

    state.blocking = [issue for issue in state.ctx.issues if issue["blocking"] and targeted(issue)]
    state.revoked = [issue for issue in state.revocations if targeted(issue)]
    if state.filters["task_id"] is not None:
        entry = state.built["task_index"].get(state.filters["task_id"])
        if entry and entry["node"].get("local_qualification") == "revoked":
            entry["node"]["planning_state"] = "revoked"


def _resolve_knowledge_projection_status(_owner, state):
    state.committed_partial = False
    state.local_partial = bool(state.progress["partial"])
    state.partial = state.local_partial if state.mode != "main" else state.committed_partial
    state.awaiting_3c = sum(1 for n in state.layers["flows"] if n["planning_state"] == "3b_adopted_awaiting_3c")
    state.orphans = sorted(n["id"] for n in state.layers["requirements"]
                     if n["planning_state"] in ("legacy_unmapped", "blocked") and state.chain["present"])
    if state.blocking:
        state.status = "blocked"
    elif state.revoked:
        state.status = "revoked"
    elif state.partial:
        state.status = "partial_planning"
    elif state.legacy:
        state.status = "legacy_unmapped"
    else:
        state.status = "ok"

    state.policy = state.chain.get("policy") if isinstance(state.chain.get("policy"), dict) else {}
    state.switch = state.policy.get("switch_boundary") if isinstance(state.policy.get("switch_boundary"), dict) else {}
    state.default_route = state.switch.get("default_route") if state.policy else None
    state.manifests = state.built["manifests"]
    state.runtime_verified = bool(
        state.provenance["is_main_fact"] and not state.partial and state.status == "ok" and state.manifests
        and all(m.get("runtime_state") == "passed_cumulative_mvg" for m in state.manifests))
    state.provenance["snapshot_digest"] = _owner._snapshot_digest(state.mode, state.provenance, state.reader)
    for link in state.backlinks:
        link["matches_snapshot"] = bool(state.provenance.get("snapshot_commit")
                                        and link.get("source_revision") == state.provenance.get("snapshot_commit"))

    state.planning_complete = bool(
        state.status == "ok" and not state.local_partial and state.awaiting_3c == 0 and not state.orphans
        and state.chain["status"] in ("valid", "absent"))
    if state.partial:
        state.completeness = "partial_planning"
    elif state.status == "legacy_unmapped":
        state.completeness = "legacy_unmapped"
    elif state.status in ("blocked", "revoked"):
        state.completeness = state.status
    else:
        state.completeness = "complete_for_committed_scope" if state.planning_complete else "incomplete_for_committed_scope"
    state.default_b_enabled = bool(state.provenance["is_main_fact"] and state.default_route == "B" and state.status == "ok"
                             and state.chain.get("policy_valid") and state.chain["status"] == "valid")


def _format_knowledge_projection_report(_owner, state):
    state.issues = state.ctx.issues
    state.summary = {name: len(nodes) for name, nodes in state.layers.items()}
    state.summary.update(edges=len(state.built["edges"]), topology_edges=state.built["topology_edge_count"],
                   blocked=sum(1 for i in state.issues if i["status"] == "blocked"),
                   stale=sum(1 for i in state.issues if i["status"] == "stale"),
                   revoked=sum(1 for i in state.issues if i["status"] == "revoked"),
                   invalid_evidence=sum(1 for i in state.issues if i["status"] == "invalid_evidence"),
                   awaiting_3c=state.awaiting_3c, orphan_requirements=len(state.orphans),
                   non_flow_governed=sum(1 for n in state.layers["requirements"] if n["planning_state"] == "non_flow_governed"))
    state.layers_out = dict(state.layers)
    state.layers_out["impact"] = state.impact
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": state.status not in ("blocked", "revoked"),
        "status": state.status,
        "mode": state.mode,
        "filters": state.filters,
        "target_found": state.found,
        "provenance": state.provenance,
        "planning_completeness": state.completeness,
        "planning_complete": state.planning_complete,
        "planning_progress": {"committed_partial": state.committed_partial, "partial": state.partial,
                              "workspace_local_progress": state.progress},
        "runtime_verified": state.runtime_verified,
        "default_b_enabled": state.default_b_enabled,
        "policy_default_route": state.default_route,
        "catalog": {key: state.chain.get(key) for key in ("present", "status", "revision", "scopes")},
        "records": sorted(state.ctx.records.values(), key=lambda r: r["path"]),
        "layers": state.layers_out,
        "edges": state.built["edges"],
        "manifests": state.manifests,
        "backlinks": state.backlinks,
        "pending_operations": state.pending,
        "local_recovery_status": state.recovery,
        "local_clear_boundary": _owner._local_clear_boundary(state.ctx, state.chain, state.manifests, state.clears, state.recovery),
        "chapter6_reopen": {"tasks": state.reopen["tasks"], "plans": state.reopen["plans"], "scopes": state.reopen["scopes"],
                            "global": state.reopen["global"], "damaged": state.reopen["damaged"],
                            "durable_stop_loss": state.durable},
        "issues": state.issues,
        "diagnostics": [issue["diagnostic"] for issue in state.issues],
        "warnings": state.warnings,
        "summary": state.summary,
        "knowledge_boundary": state.knowledge_boundary,
        "vocabulary": {"planning_states": list(_owner.PLANNING_STATES), "implementation_states": list(_owner.IMPLEMENTATION_STATES),
                       "runtime_states": list(_owner.RUNTIME_STATES), "evidence_levels": list(_owner.EVIDENCE_LEVELS),
                       "obligation_classes": list(_owner.OBLIGATION_CLASSES)},
        "invariants": dict(_owner.INVARIANTS),
    }


def build_b_route_knowledge_projection(
    _owner, root: Path, *, mode: str, scope_id: str | None, flow_id: str | None,
    capability_id: str | None, task_id: str | None, compute_impact: bool,
) -> dict[str, Any]:
    """Build the read-only derived projection; raises CodecError only for invalid arguments."""
    mode = _owner.validate_mode(mode)
    filters = {
        "scope_id": _owner.validate_filter("scope_id", scope_id),
        "flow_id": _owner.validate_filter("flow_id", flow_id),
        "capability_id": _owner.validate_filter("capability_id", capability_id),
        "task_id": _owner.validate_filter("task_id", task_id),
    }
    if not isinstance(root, (str, Path)) or not str(root).strip():
        raise _owner._invalid_argument("repository root directory", type(root).__name__)
    raw_root = Path(root)
    try:
        for ancestor in reversed((raw_root.absolute(), *raw_root.absolute().parents)):
            _owner.inventory.no_reparse(ancestor)
    except ValueError as exc:
        raise _owner._invalid_argument("repository root without reparse ancestors", str(exc)[:200],
                                _owner.codec.Stage.PATH, _owner.codec.ReasonCode.UNSAFE_PATH) from exc
    root = raw_root.resolve()
    if not root.is_dir():
        raise _owner._invalid_argument("existing repository root directory", str(root))

    state = KnowledgeProjection(root, mode, filters, compute_impact)
    _observe_knowledge_authority_and_evidence(_owner, state)
    _observe_targeted_knowledge_projection(_owner, state)
    _resolve_knowledge_projection_status(_owner, state)
    return _format_knowledge_projection_report(_owner, state)
