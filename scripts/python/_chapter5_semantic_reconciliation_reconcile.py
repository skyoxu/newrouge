"""Reconcile delivery semantics and publish readiness evidence."""

from __future__ import annotations

import _chapter5_semantic_reconciliation_acceptance as _acceptance
import _chapter5_semantic_reconciliation_dependencies as _dependencies
from pathlib import Path
from typing import Any


def _match_delivery_obligations(m, snapshot, requirements, by_block, match_decisions, findings):
    matched_requirements: set[str] = set()
    obligation_to_requirements: dict[str, list[str]] = {}
    for obligation in snapshot.get("semantic_inventory", []):
        if not isinstance(obligation, dict) or obligation.get("delivery_relevant") is not True:
            continue
        oid = str(obligation.get("obligation_id") or "")
        source_ids = [str(x) for x in obligation.get("source_block_ids", [])]
        candidates = sorted({
            rid for block_id in source_ids for rid in by_block.get(block_id, [])
            if str(requirements.get(rid, {}).get("status", "active")).casefold() == "active"
        })
        override = match_decisions.get(oid, {})
        explicit_ids = [
            str(x) for x in override.get("chapter3_requirement_ids", [])
            if str(x) in requirements
        ]
        if explicit_ids:
            candidates = sorted(set(explicit_ids))
        if not candidates:
            findings.append({
                "finding_type": "source_semantic",
                "status": "missing_in_ch3",
                "global_gate": "orphan_delivery_semantic",
                "obligation_id": oid,
                "source_block_ids": source_ids,
                "chapter5_obligation": obligation.get("statement"),
                "priority": obligation.get("priority", "P2"),
                "action": "route_to_source_owner",
            })
            obligation_to_requirements[oid] = []
            continue

        scored = sorted(
            (
                m.semantic_similarity(str(obligation.get("statement") or ""), str(requirements[rid].get("statement") or "")),
                rid,
            )
            for rid in candidates
        )
        score, best_rid = scored[-1]
        status = str(override.get("status") or "").strip()
        rationale = str(override.get("rationale") or "").strip()
        if status not in m.ALLOWED_MATCH_STATUS or (status != "needs_human_decision" and not rationale):
            # Lexical similarity is diagnostic only. A semantic verdict must be explicit
            # and carry review rationale; otherwise fail closed for independent review.
            status = "needs_human_decision"
        chosen = sorted(set(explicit_ids or [best_rid]))
        matched_requirements.update(chosen)
        obligation_to_requirements[oid] = chosen
        findings.append({
            "finding_type": "source_semantic",
            "status": status,
            "obligation_id": oid,
            "source_block_ids": source_ids,
            "chapter3_requirement_ids": chosen,
            "chapter5_obligation": obligation.get("statement"),
            "similarity": round(score, 4),
            "priority": obligation.get("priority", "P2"),
            "action": str(override.get("action") or ("keep" if status == "equivalent" else "review")),
            "rationale": rationale,
        })
    return matched_requirements



def _append_requirement_findings(requirements, matched_requirements, task_sinks, task, task_id, findings):
    for rid, requirement in sorted(requirements.items()):
        if str(requirement.get("status", "active")).casefold() != "active":
            continue
        if requirement.get("delivery_relevant") is not True:
            continue
        if rid not in matched_requirements:
            findings.append({
                "finding_type": "source_semantic",
                "status": "invented_in_ch3",
                "chapter3_requirement_ids": [rid],
                "source_block_ids": list(requirement.get("source_block_ids", [])),
                "chapter5_obligation": None,
                "priority": requirement.get("priority", "P2"),
                "action": "review_upstream_claim",
            })
            continue
        non_task_sinks = [
            sink for sink in requirement.get("non_task_sinks", [])
            if isinstance(sink, dict) and str(sink.get("id") or "").strip()
        ]
        if not task_sinks.get(rid) and not non_task_sinks:
            findings.append({
                "finding_type": "semantic_sink",
                "status": "orphan_delivery_semantic",
                "chapter3_requirement_ids": [rid],
                "priority": requirement.get("priority", "P2"),
                "action": "assign_explainable_sink",
            })

    for rid in task["semantic_refs"]:
        if rid not in requirements or str(requirements[rid].get("status", "active")).casefold() != "active":
            findings.append({
                "finding_type": "task_claim",
                "status": "unsupported_task_claim",
                "task_id": task_id,
                "chapter3_requirement_ids": [rid],
                "action": "remove_or_reconcile_task_claim",
            })



def _review_overlap(m, task, decisions):
    overlap_decisions = decisions.get("overlap_decisions", [])
    if not isinstance(overlap_decisions, list):
        overlap_decisions = []
    overlap_by_task = {
        m._canonical_task_id(row.get("other_task_id")): row
        for row in overlap_decisions
        if isinstance(row, dict) and m._canonical_task_id(row.get("other_task_id"))
    }
    overlap_reviews: list[dict[str, Any]] = []
    for other in task["implementation_overlap_candidates"]:
        decision = overlap_by_task.get(m._canonical_task_id(other), {})
        status = str(decision.get("status") or "").strip()
        rationale = str(decision.get("rationale") or "").strip()
        if status not in m.ALLOWED_OVERLAP_DECISIONS or not rationale:
            status = "needs_human_decision"
        overlap_reviews.append({
            "other_task_id": m._canonical_task_id(other),
            "status": status,
            "rationale": rationale,
        })
    return overlap_reviews



def _append_constraint_edges(task, topology_edges):
    for overlay in task["overlay_refs"]:
        for rid in task["semantic_refs"]:
            topology_edges.append({
                "source_type": "requirement", "source_id": rid,
                "target_type": "overlay", "target_id": overlay,
                "relation": "constrained_by",
            })
    for contract in task["contract_refs"]:
        for rid in task["semantic_refs"]:
            topology_edges.append({
                "source_type": "requirement", "source_id": rid,
                "target_type": "contract", "target_id": contract,
                "relation": "constrained_by",
            })



def _readiness_findings(m, all_findings, dependency_corrections, overlap_reviews, source_errors, authority_errors, decisions):
    blocking: list[dict[str, Any]] = []
    concerns: list[dict[str, Any]] = []
    for finding in all_findings:
        status = str(finding.get("status") or "")
        priority = str(finding.get("priority") or "P2").upper()
        if status in m.BLOCKING_FINDINGS:
            blocking.append(finding)
        elif status in {"missing_in_ch3", "orphan_delivery_semantic"}:
            (blocking if priority in {"P0", "P1"} else concerns).append(finding)
        elif status == "needs_human_decision":
            # An unresolved semantic/authority verdict is never a closable concern.
            blocking.append(finding)
        elif status == "partial":
            if priority in {"P0", "P1"}:
                blocking.append(finding)
            else:
                concerns.append(finding)
    for row in dependency_corrections:
        if row.get("action") == "needs_human_decision":
            blocking.append({"finding_type": "dependency", "status": "dependency_unresolved", **row})
    for row in overlap_reviews:
        if row.get("status") == "needs_human_decision":
            concerns.append({"finding_type": "overlap", **row})
    if source_errors:
        blocking.extend({"finding_type": "source_scope", "status": value} for value in source_errors)
    if authority_errors:
        blocking.extend(
            {"finding_type": "authority_scope", "status": value}
            for value in authority_errors
        )

    allow_concerns = bool(decisions.get("allow_concerns", False))
    readiness = "BLOCKED" if blocking else ("CONCERNS" if concerns else "READY")
    closure_allowed = readiness == "READY" or (readiness == "CONCERNS" and allow_concerns)
    return blocking, concerns, allow_concerns, readiness, closure_allowed



def _reconciliation_files(m, root, manifest_path, ledger_path, snapshot, semantics_path, task, task_id,
                          authority_scope, authority_reconciliation, authority_errors, all_findings,
                          dependency_corrections, final_dependencies, overlap_reviews, acceptance_coverage,
                          topology_edges, blocking, concerns, readiness, closure_allowed, allow_concerns,
                          out_path, readiness_path):
    input_fingerprint = m.build_chapter5_input_fingerprint(
        root,
        manifest_path=manifest_path or (root / m.DEFAULT_SOURCE_MANIFEST),
        ledger_path=ledger_path or (root / m.DEFAULT_SOURCE_LEDGER),
        snapshot=snapshot,
        semantics_path=semantics_path,
        task=task,
        authority_scope=authority_scope,
        authority_reconciliation=authority_reconciliation,
    )

    reconciliation = {
        "schema_version": m.RECONCILIATION_SCHEMA,
        "generated_at_utc": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "task_id": str(task_id),
        "source_revision": snapshot.get("source_revision"),
        "extraction_b_snapshot_id": snapshot.get("extraction_b_snapshot_id"),
        "cache_key": snapshot.get("cache_key"),
        "chapter3_topology_sha256": "sha256:" + m._sha_file(semantics_path) if semantics_path.is_file() else None,
        "global_audit_completed": snapshot.get("status") == "complete",
        "source_scope": snapshot.get("source_scope", []),
        "authority_scope": authority_scope,
        "authority_scope_errors": authority_errors,
        "authority_reconciliation": authority_reconciliation,
        "input_fingerprint": input_fingerprint,
        "findings": all_findings,
        "dependency_corrections": dependency_corrections,
        "final_dependencies": sorted(final_dependencies),
        "overlap_reviews": overlap_reviews,
        "acceptance_coverage": acceptance_coverage,
        "topology_edges": topology_edges,
        "summary": {
            "missing": sum(1 for row in all_findings if row.get("status") == "missing_in_ch3"),
            "partial": sum(1 for row in all_findings if row.get("status") in {"partial", "partial_acceptance"}),
            "invented": sum(1 for row in all_findings if row.get("status") == "invented_in_ch3"),
            "conflicts": sum(1 for row in all_findings if row.get("status") == "conflict_with_adr"),
            "orphan_delivery_semantic": sum(1 for row in all_findings if row.get("status") == "orphan_delivery_semantic" or row.get("global_gate") == "orphan_delivery_semantic"),
            "orphan_acceptance": sum(1 for row in all_findings if row.get("status") == "orphan_acceptance"),
            "blocking_count": len(blocking),
            "concern_count": len(concerns),
        },
    }
    readiness_doc = {
        "schema_version": m.READINESS_SCHEMA,
        "generated_at_utc": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "task_id": str(task_id),
        "source_revision": snapshot.get("source_revision"),
        "extraction_b_snapshot_id": snapshot.get("extraction_b_snapshot_id"),
        "cache_key": snapshot.get("cache_key"),
        "reconciliation_sha256": "sha256:" + m._canonical_sha(reconciliation),
        "input_fingerprint": input_fingerprint,
        "readiness": readiness,
        "closure_allowed": closure_allowed,
        "allow_concerns": allow_concerns,
        "blocking_findings": blocking,
        "concerns": concerns,
    }
    m._write_json(out_path, reconciliation)
    m._write_json(readiness_path, readiness_doc)
    m._write_json(root / m.DEFAULT_RECONCILIATION_DIR / "latest.json", reconciliation)
    m._write_json(root / m.DEFAULT_READINESS_DIR / "latest.json", readiness_doc)
    return reconciliation, readiness_doc


def reconcile(
    m,
    root: Path,
    *,
    task_id: str,
    snapshot_path: Path,
    semantics_path: Path,
    decisions_path: Path | None,
    out_path: Path,
    readiness_path: Path,
    manifest_path: Path | None,
    ledger_path: Path | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    snapshot = m._load_json(snapshot_path, {})
    semantics = m._load_json(semantics_path, {})
    decisions = m._load_json(decisions_path, {}) if decisions_path and decisions_path.is_file() else {}
    source_errors = list(snapshot.get("source_scope_errors", []))
    if snapshot.get("schema_version") != m.SNAPSHOT_SCHEMA or snapshot.get("status") != "complete":
        source_errors.append("extraction_b_snapshot_not_complete")

    requirements = {
        str(row.get("requirement_id") or ""): row
        for row in semantics.get("requirements", [])
        if isinstance(row, dict) and str(row.get("requirement_id") or "").strip()
    }
    by_block: dict[str, list[str]] = {}
    for rid, row in requirements.items():
        for block_id in row.get("source_block_ids", []):
            by_block.setdefault(str(block_id), []).append(rid)

    task_rows = m._load_task_rows(root)
    task = m._task_bundle(task_rows, task_id)
    authority_scope, authority_errors = m.build_task_authority_scope(root, task)
    authority_scope = m.augment_authority_scope_from_acceptance_links(root, authority_scope, decisions)
    authority_reconciliation, authority_findings = m._authority_decisions(decisions, authority_scope)
    task_sinks = m._all_task_sinks(task_rows)
    match_decisions = m._decision_by_id(decisions, "match_decisions", "obligation_id")

    findings: list[dict[str, Any]] = list(authority_findings)
    matched_requirements = _match_delivery_obligations(m, snapshot, requirements, by_block, match_decisions, findings)
    _append_requirement_findings(requirements, matched_requirements, task_sinks, task, task_id, findings)
    acceptance_findings, acceptance_coverage, topology_edges = _acceptance._check_acceptance(
        m, root, task_id, task, decisions, requirements, authority_scope
    )
    findings.extend(acceptance_findings)
    dependency_corrections, final_dependencies = _dependencies._check_dependencies(
        m, task_rows, task, task_id, decisions, findings
    )
    overlap_reviews = _review_overlap(m, task, decisions)
    _append_constraint_edges(task, topology_edges)
    blocking, concerns, allow_concerns, readiness, closure_allowed = _readiness_findings(
        m, findings, dependency_corrections, overlap_reviews, source_errors, authority_errors, decisions
    )
    return _reconciliation_files(
        m, root, manifest_path, ledger_path, snapshot, semantics_path, task, task_id, authority_scope,
        authority_reconciliation, authority_errors, findings, dependency_corrections, final_dependencies,
        overlap_reviews, acceptance_coverage, topology_edges, blocking, concerns, readiness, closure_allowed,
        allow_concerns, out_path, readiness_path,
    )
