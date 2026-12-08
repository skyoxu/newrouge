"""Check task acceptance links and requirement coverage."""

from __future__ import annotations

from typing import Any
import _b_route_chapter5_readiness_reconcile_authority as _reconcile_authority


def _collect_view_acceptance(m, view_rows, loaded_plans, validated_tid, add_blocking):
    acceptance_list: list[str] = []
    task_semantic_refs: set[str] = set()
    overlap_candidates: set[str] = set()
    for vrow in view_rows:
        for acc in vrow.get("acceptance") or []:
            text = str(acc or "").strip()
            if text and text not in acceptance_list:
                acceptance_list.append(text)
        for sref in vrow.get("semantic_refs") or []:
            if str(sref or "").strip():
                task_semantic_refs.add(str(sref).strip())
        for ov in vrow.get("implementation_overlap_candidates") or []:
            if str(ov or "").strip():
                overlap_candidates.add(str(ov).strip())

    # Check unsupported task semantic_refs claims not in committed applicable requirements.
    all_plan_req_ids = {
        r["requirement_id"]
        for (_pref, _praw, pdoc) in loaded_plans.values()
        for r in (pdoc.get("requirements") or [])
    }
    for sref in sorted(task_semantic_refs):
        if sref not in all_plan_req_ids:
            add_blocking(
                {
                    "finding_type": "task_claim",
                    "status": "unsupported_task_claim",
                    "priority": "P1",
                    "requirement_id": sref,
                    "reason": f"task semantic_ref {sref} not declared in committed applicable plans",
                },
                rstage="3C",
            )

    if not acceptance_list:
        add_blocking(
            {
                "finding_type": "acceptance",
                "category": "acceptance-refs",
                "status": "missing_acceptance",
                "priority": "P1",
                "reason": f"task {validated_tid} has no acceptance criteria in business views",
            },
            rstage="3C",
        )
    return acceptance_list, overlap_candidates


def _index_acceptance_links(m, decisions_doc, acceptance_list, add_blocking):
    raw_acc_links = decisions_doc.get("acceptance_links")
    links_by_index: dict[int, dict[str, Any]] = {}
    if "acceptance_links" in decisions_doc and raw_acc_links is not None:
        if type(raw_acc_links) is not list:
            add_blocking(
                {
                    "finding_type": "decisions_schema",
                    "status": "invalid_decisions_schema",
                    "priority": "P1",
                    "field": "acceptance_links",
                    "reason": "decisions.acceptance_links must be a list",
                },
                rstage="5",
            )
        else:
            for idx_l, row in enumerate(raw_acc_links):
                if type(row) is not dict:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_decisions_schema",
                            "priority": "P1",
                            "field": "acceptance_links",
                            "reason": f"decisions.acceptance_links[{idx_l}] must be an object",
                        },
                        rstage="5",
                    )
                    continue
                aidx = row.get("acceptance_index")
                if type(aidx) is not int or aidx < 1 or aidx > len(acceptance_list):
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "invalid_acceptance_index",
                            "priority": "P1",
                            "field": "acceptance_links",
                            "acceptance_index": aidx,
                            "reason": f"decisions.acceptance_links[{idx_l}] has out-of-range or non-int acceptance_index={aidx} (valid: 1..{len(acceptance_list)})",
                        },
                        rstage="5",
                    )
                    continue
                if aidx in links_by_index:
                    add_blocking(
                        {
                            "finding_type": "decisions_schema",
                            "status": "duplicate_decision_key",
                            "priority": "P1",
                            "field": "acceptance_links",
                            "acceptance_index": aidx,
                            "reason": f"duplicate acceptance_links entry for acceptance_index={aidx}",
                        },
                        rstage="5",
                    )
                    continue
                links_by_index[aidx] = row
    return links_by_index


def _reconcile_acceptance(
    m,
    root_path, view_rows, loaded_plans, validated_tid, entity_id, decisions_doc, authority_scope,
    state, add_blocking,
):
    acceptance_list, overlap_candidates = _collect_view_acceptance(m, view_rows, loaded_plans, validated_tid, add_blocking)
    links_by_index = _index_acceptance_links(m, decisions_doc, acceptance_list, add_blocking)
    refs = _reconcile_authority._authority_and_provenance(m, root_path, authority_scope, loaded_plans, view_rows, state)
    _reconcile_authority._record_authority_digests(m, authority_scope, refs.record_decision_file_digest)
    applicable_req_ids = state.applicable_req_ids
    deferred_req_ids = state.deferred_req_ids
    acceptance_coverage: dict[str, list[int]] = {
        rid: [] for rid in sorted(applicable_req_ids - deferred_req_ids)
    }
    topology_edges: list[dict[str, Any]] = []
    for rid in sorted(applicable_req_ids):
        topology_edges.append(
            {
                "source_type": "requirement",
                "source_id": rid,
                "target_type": "task",
                "target_id": entity_id,
                "relation": "implemented_by",
                "contribution": "chapter5_stabilized",
            }
        )

    for idx, acc_text in enumerate(acceptance_list, 1):
        link = links_by_index.get(idx)
        _check_acceptance_link(m,
            idx, acc_text, link, refs, applicable_req_ids, entity_id, acceptance_coverage, topology_edges, add_blocking,
        )

    for rid, covered_indices in sorted(acceptance_coverage.items()):
        if not covered_indices:
            add_blocking(
                {
                    "finding_type": "acceptance",
                    "category": "acceptance-refs",
                    "status": "partial_acceptance",
                    "priority": "P1",
                    "requirement_id": rid,
                    "reason": f"applicable requirement {rid} is omitted from Task {validated_tid} acceptance_links",
                },
                rstage="3C",
            )

    return acceptance_coverage, topology_edges, overlap_candidates, refs.decision_referenced_file_digests


def _check_acceptance_link(
    m,
    idx, acc_text, link, refs, applicable_req_ids, entity_id, acceptance_coverage, topology_edges, add_blocking,
):
    if link is None:
        add_blocking(
            {
                "finding_type": "acceptance",
                "category": "acceptance-refs",
                "status": "orphan_acceptance",
                "priority": "P1",
                "acceptance_index": idx,
                "acceptance": acc_text,
                "reason": f"acceptance[{idx}] lacks explicit Chapter 5 acceptance_links decision",
            },
            rstage="5",
        )
        return
    req_ids = sorted({str(x).strip() for x in (link.get("requirement_ids") or []) if str(x).strip()})
    auth_refs = sorted(
        {str(x).strip().replace("\\", "/") for x in (link.get("authority_refs") or []) if str(x).strip()}
    )
    parsed_refs = m._parse_acceptance_refs(acc_text)
    link_test_refs = [
        str(x).strip().replace("\\", "/") for x in (link.get("test_refs") or []) if str(x).strip()
    ]
    all_test_refs = sorted(set(parsed_refs + link_test_refs))

    if not req_ids and not auth_refs:
        add_blocking(
            {
                "finding_type": "acceptance",
                "category": "acceptance-refs",
                "status": "orphan_acceptance",
                "priority": "P1",
                "acceptance_index": idx,
                "reason": f"acceptance[{idx}] links to neither requirement_ids nor authority_refs",
            },
            rstage="5",
        )
    if not parsed_refs or not all_test_refs:
        add_blocking(
            {
                "finding_type": "acceptance",
                "category": "acceptance-refs",
                "status": "untraceable_acceptance",
                "priority": "P1",
                "acceptance_index": idx,
                "reason": f"acceptance[{idx}] lacks explicit Refs: test/verification path",
            },
            rstage="3C",
        )

    _resolve_acceptance_test_refs(m, idx, parsed_refs, link_test_refs, refs, add_blocking)
    _check_acceptance_scope(m, idx, req_ids, auth_refs, applicable_req_ids, refs.allowed_authority_tokens, add_blocking)
    _link_acceptance_requirements(m, idx, acc_text, req_ids, entity_id, acceptance_coverage, topology_edges)


def _resolve_acceptance_test_refs(m, idx, parsed_refs, link_test_refs, refs, add_blocking):
    resolved_stage5_test_refs: set[str] = set()
    for tref in sorted(set(link_test_refs)):
        if not refs.is_valid_test_verification_ref(tref):
            add_blocking(
                {
                    "finding_type": "acceptance",
                    "category": "acceptance-refs",
                    "status": "untraceable_acceptance",
                    "priority": "P1",
                    "acceptance_index": idx,
                    "test_ref": tref,
                    "reason": f"acceptance[{idx}] ref {tref} does not resolve to a bound Stage-5 manifest test, existing test verification file, or bound other_verification_ref",
                },
                rstage="5",
            )
        else:
            resolved_stage5_test_refs.add(tref)
            refs.record_decision_file_digest(tref, "5")
    for pref_tok in sorted(set(parsed_refs)):
        if refs.is_valid_test_verification_ref(pref_tok):
            resolved_stage5_test_refs.add(pref_tok)
            refs.record_decision_file_digest(pref_tok, "5")
            continue
        prov_rel = refs.resolve_provenance_anchor(pref_tok)
        if prov_rel is not None:
            refs.record_decision_file_digest(prov_rel, "3A")
            continue
        add_blocking(
            {
                "finding_type": "acceptance",
                "category": "acceptance-refs",
                "status": "untraceable_acceptance",
                "priority": "P1",
                "acceptance_index": idx,
                "test_ref": pref_tok,
                "reason": f"acceptance[{idx}] ref {pref_tok} does not resolve to a bound Stage-5 manifest test, existing test verification file, or bound other_verification_ref",
            },
            rstage="5",
        )
    if parsed_refs and not resolved_stage5_test_refs:
        add_blocking(
            {
                "finding_type": "acceptance",
                "category": "acceptance-refs",
                "status": "untraceable_acceptance",
                "priority": "P1",
                "acceptance_index": idx,
                "reason": f"acceptance[{idx}] resolves 3C provenance Refs: only and lacks any Stage-5 test or bound other_verification_ref",
            },
            rstage="5",
        )



def _check_acceptance_scope(m, idx, req_ids, auth_refs, applicable_req_ids, allowed_authority_tokens, add_blocking):
    out_of_scope = [rid for rid in req_ids if rid not in applicable_req_ids]
    if out_of_scope:
        add_blocking(
            {
                "finding_type": "acceptance",
                "category": "acceptance-refs",
                "status": "out_of_task_scope",
                "priority": "P1",
                "acceptance_index": idx,
                "requirement_ids": out_of_scope,
                "reason": f"acceptance[{idx}] references out-of-scope requirement(s): {out_of_scope}",
            },
            rstage="3C",
        )
    for aref in auth_refs:
        if aref not in allowed_authority_tokens and aref.upper() not in allowed_authority_tokens:
            add_blocking(
                {
                    "finding_type": "acceptance",
                    "category": "acceptance-refs",
                    "status": "untraceable_acceptance",
                    "priority": "P1",
                    "acceptance_index": idx,
                    "authority_ref": aref,
                    "reason": f"acceptance[{idx}] authority_ref {aref} is not bound in Task authority scope",
                },
                rstage="4",
            )



def _link_acceptance_requirements(m, idx, acc_text, req_ids, entity_id, acceptance_coverage, topology_edges):
    acc_id = "AC-T" + entity_id + "-" + m._sha_text(entity_id + "\0" + acc_text)[:12]
    topology_edges.append(
        {
            "source_type": "task",
            "source_id": entity_id,
            "target_type": "acceptance",
            "target_id": acc_id,
            "relation": "verified_by",
        }
    )
    for rid in req_ids:
        if rid in acceptance_coverage:
            acceptance_coverage[rid].append(idx)
        topology_edges.append(
            {
                "source_type": "requirement",
                "source_id": rid,
                "target_type": "acceptance",
                "target_id": acc_id,
                "relation": "accepted_by",
            }
        )
