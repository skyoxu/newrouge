"""Build semantic conservation reports and merge projected edges."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate(
    m,
    root: Path,
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    stage: str,
    candidates: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    projection = m.projection_checks(root, ledger, semantics)
    closure = {
        "delivery_requirement_count": 0,
        "orphan_delivery_requirements": [],
        "invalid_task_semantic_refs": [],
        "complexity_violations": [],
        "task_coverage": [],
    }
    task_edges = []
    if stage == "closure":
        closure, task_edges = m.closure_checks(semantics, candidates)
    blocking_counts = {
        "binding_mismatches": len(projection["binding_mismatches"]),
        "duplicate_accounting_blocks": len(projection["duplicate_accounting_blocks"]),
        "unaccounted_source_blocks": len(projection["unaccounted_source_blocks"]),
        "unknown_accounting_blocks": len(projection["unknown_accounting_blocks"]),
        "invalid_semantics": len(projection["invalid_semantics"]),
        "invalid_source_accounting": len(projection["invalid_source_accounting"]),
        "source_hash_drift": len(projection["source_hash_drift"]),
        "unresolved_delivery_potential": len(projection["unresolved_delivery_potential"]),
        "orphan_delivery_requirements": len(closure["orphan_delivery_requirements"]),
        "invalid_task_semantic_refs": len(closure["invalid_task_semantic_refs"]),
        "complexity_violations": len(closure["complexity_violations"]),
    }
    blocked = any(value > 0 for value in blocking_counts.values())
    report = {
        "schema_version": "chapter3.semantic-conservation-report.v1",
        "generated_at_utc": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "stage": stage,
        "source_revision": ledger.get("source_revision"),
        "source_manifest_sha256": ledger.get("source_manifest_sha256"),
        "status": "blocked" if blocked else "passed",
        "blocking_counts": blocking_counts,
        "source_coverage": {
            "source_block_count": projection["source_block_count"],
            "accounted_count": projection["source_block_count"] - len(projection["unaccounted_source_blocks"]),
            "unaccounted_count": len(projection["unaccounted_source_blocks"]),
        },
        "semantic_coverage": {
            "semantic_requirement_count": projection["semantic_requirement_count"],
            "invalid_count": len(projection["invalid_semantics"]),
            "unresolved_delivery_potential_count": len(projection["unresolved_delivery_potential"]),
        },
        "task_coverage": {
            "delivery_requirement_count": closure["delivery_requirement_count"],
            "orphan_count": len(closure["orphan_delivery_requirements"]),
            "invalid_task_ref_count": len(closure["invalid_task_semantic_refs"]),
        },
        "details": {**projection, **closure},
    }
    return report, task_edges


def merge_edges(m, base_edges: dict[str, Any] | None, task_edges: list[dict[str, Any]], source_revision: Any) -> dict[str, Any]:
    rows = []
    seen = set()
    for edge in list((base_edges or {}).get("edges", [])) + task_edges:
        if not isinstance(edge, dict):
            continue
        key = (
            edge.get("source_type"),
            edge.get("source_id"),
            edge.get("target_type"),
            edge.get("target_id"),
            edge.get("relation"),
        )
        if key in seen:
            continue
        seen.add(key)
        rows.append(edge)
    return {
        "schema_version": "newrouge.topology-edges.v1",
        "generated_at_utc": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "source_revision": source_revision,
        "edges": rows,
    }
