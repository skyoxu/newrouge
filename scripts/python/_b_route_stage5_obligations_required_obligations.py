"""Stage5 obligations required obligations."""

from __future__ import annotations

from typing import Any


def _validate_required_obligations(
    _owner, bound_required_flow_ids, catalog, conserved_task_ids, expanded_required_flows,
    hit_flows, plan_id, plan_reqs_by_id, plan_verif_by_req, request, root, snapshot,
    virtual_files,
):
    req_obligations = list(request.get("obligations") or [])
    _owner._require(
        bool(req_obligations),
        "at least one governed Stage-5 obligation",
        plan_id,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="5",
    )

    conserved_set = set(conserved_task_ids)
    catalog_flow_ids = {r["definition_id"] for r in catalog["definition_owners"] if r["kind"] == "flow"}
    seen_obl_ids: set[str] = set()
    covered_flows_in_obls: set[str] = set()
    covered_tests_in_obls: set[str] = set()
    covered_reqs_in_obls: set[str] = set()
    tests_by_flow_in_obls: dict[str, set[str]] = {}
    obls_by_tid: dict[int, list[dict[str, Any]]] = {tid: [] for tid in conserved_task_ids}

    for ospec in req_obligations:
        oid = ospec["id"]
        cat = _check_obligation_category_and_ids(_owner,
            ospec, oid, seen_obl_ids, bound_required_flow_ids, hit_flows, expanded_required_flows,
        )
        _check_obligation_content(_owner, ospec, oid)
        _verify_obligation_scope_and_refs(_owner,
            ospec, oid, conserved_set, conserved_task_ids, obls_by_tid, plan_reqs_by_id, plan_verif_by_req, root, snapshot, virtual_files,
        )
        if cat != "out_of_scope_future":
            covered_flows_in_obls.update(ospec["flow_ids"])
            covered_tests_in_obls.update(ospec["test_ids"])
            covered_reqs_in_obls.update(ospec["requirement_ids"])
            for fid in ospec["flow_ids"]:
                tests_by_flow_in_obls.setdefault(fid, set()).update(ospec["test_ids"])
    return (
        catalog_flow_ids, conserved_set, covered_flows_in_obls, covered_reqs_in_obls,
        covered_tests_in_obls, obls_by_tid, req_obligations, seen_obl_ids, tests_by_flow_in_obls,
    )


def _check_obligation_category_and_ids(_owner, ospec, oid, seen_obl_ids, bound_required_flow_ids, hit_flows, expanded_required_flows):
    _owner._require(
        oid not in seen_obl_ids,
        "unique obligation IDs in Stage-5 request",
        oid,
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=oid,
        return_stage="5",
    )
    seen_obl_ids.add(oid)
    _owner._require(
        not ospec.get("claimed_passed", False),
        "Stage-5 binding never claims runtime pass",
        {"obligation_id": oid, "claimed_passed": True},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=oid,
        return_stage="5",
    )
    cat = ospec["category"]
    _owner._require(
        cat in _owner._OBL_CATEGORIES,
        list(_owner._OBL_CATEGORIES),
        cat,
        _owner.codec.ReasonCode.INVALID_ENUM,
        entity_id=oid,
        return_stage="5",
    )
    if cat == "out_of_scope_future":
        _owner._require(
            not ospec.get("force_implement_now", False),
            "out_of_scope_future obligation must not force immediate implementation",
            {"obligation_id": oid, "force_implement_now": True},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=oid,
            return_stage="5",
        )
        for fid in ospec["flow_ids"]:
            _owner._require(
                fid not in bound_required_flow_ids and fid not in hit_flows and fid not in expanded_required_flows,
                "existing required or impacted flow cannot be classified as out_of_scope_future",
                {"obligation_id": oid, "flow_id": fid},
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=oid,
                return_stage="5",
            )
    return cat


def _check_obligation_content(_owner, ospec, oid):
    ex_basis = ospec.get("exemption_basis")
    if ex_basis is not None:
        _owner._require(
            ex_basis == "3b_applicability",
            "exemption_basis must be '3b_applicability' (labels/N/A/none cannot exempt MVG)",
            {"obligation_id": oid, "exemption_basis": ex_basis},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=oid,
            return_stage="5",
        )
    if ospec.get("exemption_rationale") is not None:
        _owner._require(
            _owner._is_substantive_text(ospec["exemption_rationale"]),
            "substantive non-N/A exemption_rationale",
            {"obligation_id": oid, "exemption_rationale": ospec["exemption_rationale"]},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=oid,
            return_stage="5",
        )
    _owner._require(
        _owner._is_substantive_text(ospec["responsibility"]),
        "substantive non-N/A obligation responsibility",
        {"obligation_id": oid, "responsibility": ospec["responsibility"]},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=oid,
        return_stage="5",
    )
    # No duplicate requirement_ids / flow_ids / test_ids inside one obligation (anti-double-counting).
    for list_field in ("requirement_ids", "flow_ids", "test_ids"):
        vals = ospec[list_field]
        _owner._require(
            len(vals) == len(set(vals)),
            f"deduplicated {list_field} in obligation {oid}",
            vals,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=oid,
            return_stage="5",
        )


def _verify_obligation_scope_and_refs(
    _owner, ospec, oid, conserved_set, conserved_task_ids, obls_by_tid, plan_reqs_by_id,
    plan_verif_by_req, root, snapshot, virtual_files,
):
    for tid in ospec["task_ids"]:
        _owner._require(
            tid in conserved_set,
            "conserved Stage-4/5 task_id in obligation task_ids",
            {"obligation_id": oid, "task_id": tid, "conserved_task_ids": conserved_task_ids},
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=str(tid),
            return_stage="3C",
        )
        obls_by_tid[tid].append(ospec)
    for rid in ospec["requirement_ids"]:
        _owner._require(
            rid in plan_reqs_by_id,
            "declared plan.requirements ID in obligation",
            {"obligation_id": oid, "requirement_id": rid},
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=oid,
            return_stage="3B",
        )
        _owner._require(
            plan_verif_by_req[rid]["disposition"] != "source_gap",
            "non-source_gap disposition for obligation requirement",
            {"obligation_id": oid, "requirement_id": rid},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=rid,
            return_stage="3A",
        )
    # Validate every verification_ref on the obligation.
    for vref in ospec["verification_refs"]:
        _owner._verify_owned_ref(
            root,
            vref,
            snapshot=snapshot,
            virtual_files=virtual_files,
            entity_id=oid,
            return_stage="5",
        )
