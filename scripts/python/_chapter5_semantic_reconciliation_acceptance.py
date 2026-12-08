"""Trace task acceptance to relevant requirements and guarded authority."""

from __future__ import annotations

from typing import Any


def _check_acceptance(m, root, task_id, task, decisions, requirements, authority_scope):
    acceptance_links = decisions.get("acceptance_links", [])
    if not isinstance(acceptance_links, list):
        acceptance_links = []
    links_by_index = {
        int(row.get("acceptance_index")): row
        for row in acceptance_links
        if isinstance(row, dict) and str(row.get("acceptance_index") or "").isdigit()
    }
    acceptance_coverage: dict[str, list[int]] = {rid: [] for rid in task["semantic_refs"]}
    topology_edges: list[dict[str, Any]] = []
    for rid in task["semantic_refs"]:
        if rid in requirements:
            topology_edges.append({
                "source_type": "requirement", "source_id": rid,
                "target_type": "task", "target_id": str(task_id),
                "relation": "implemented_by",
                "contribution": "chapter5_stabilized",
            })
    acceptance_findings: list[dict[str, Any]] = []

    _link_acceptance(m, root, task_id, task, links_by_index, acceptance_findings, acceptance_coverage,
                     topology_edges, authority_scope)
    for rid, covered in acceptance_coverage.items():
        if not covered:
            acceptance_findings.append({
                "finding_type": "acceptance",
                "status": "partial_acceptance",
                "task_id": task_id,
                "chapter3_requirement_ids": [rid],
                "action": "add_verifiable_acceptance",
            })
    return acceptance_findings, acceptance_coverage, topology_edges


def _link_acceptance(m, root, task_id, task, links_by_index, acceptance_findings, acceptance_coverage,
                     topology_edges, authority_scope):
    for index, text in enumerate(task["acceptance"], 1):
        link = links_by_index.get(index)
        if not isinstance(link, dict):
            acceptance_findings.append({
                "finding_type": "acceptance",
                "status": "orphan_acceptance",
                "task_id": task_id,
                "acceptance_index": index,
                "acceptance": text,
            })
            continue
        req_ids = sorted(set(str(x) for x in link.get("requirement_ids", []) if str(x).strip()))
        authority_refs = sorted(set(str(x) for x in link.get("authority_refs", []) if str(x).strip()))
        test_refs = sorted(set(
            [str(x) for x in link.get("test_refs", []) if str(x).strip()]
            + m._parse_acceptance_test_refs(text)
        ))
        if not req_ids and not authority_refs:
            acceptance_findings.append({
                "finding_type": "acceptance",
                "status": "orphan_acceptance",
                "task_id": task_id,
                "acceptance_index": index,
                "acceptance": text,
            })
        if not test_refs:
            acceptance_findings.append({
                "finding_type": "acceptance",
                "status": "untraceable_acceptance",
                "task_id": task_id,
                "acceptance_index": index,
                "acceptance": text,
            })
        out_of_scope = [rid for rid in req_ids if rid not in task["semantic_refs"]]
        if out_of_scope:
            acceptance_findings.append({
                "finding_type": "acceptance",
                "status": "out_of_task_scope",
                "task_id": task_id,
                "acceptance_index": index,
                "chapter3_requirement_ids": out_of_scope,
                "acceptance": text,
            })
        acc_id = "AC-T" + str(task_id) + "-" + m._sha_text(str(task_id) + "\0" + text)[:12]
        topology_edges.append({
            "source_type": "task", "source_id": str(task_id),
            "target_type": "acceptance", "target_id": acc_id,
            "relation": "verified_by",
        })
        for rid in req_ids:
            if rid in acceptance_coverage:
                acceptance_coverage[rid].append(index)
            topology_edges.append({
                "source_type": "requirement", "source_id": rid,
                "target_type": "acceptance", "target_id": acc_id,
                "relation": "accepted_by",
            })
        _append_authority_edges(m, root, task_id, index, text, acc_id, authority_refs,
                                authority_scope, acceptance_findings, topology_edges)


def _append_authority_edges(m, root, task_id, index, text, acc_id, authority_refs, authority_scope,
                            acceptance_findings, topology_edges):
    for authority in authority_refs:
        authority_type, authority_id = m.resolve_acceptance_authority_ref(
            root, authority, authority_scope
        )
        if authority_type is None or authority_id is None:
            acceptance_findings.append({
                "finding_type": "acceptance",
                "status": "untraceable_acceptance",
                "task_id": task_id,
                "acceptance_index": index,
                "acceptance": text,
                "authority_ref": authority,
                "reason": "authority_ref_missing_or_unbound",
            })
            continue
        topology_edges.append({
            "source_type": "acceptance", "source_id": acc_id,
            "target_type": authority_type, "target_id": authority_id,
            "relation": "authorized_by",
        })
