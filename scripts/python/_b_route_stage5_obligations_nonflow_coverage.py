"""Stage5 obligations nonflow coverage."""

from __future__ import annotations


def _verify_nonflow_coverage(
    _owner, covered_reqs_in_obls, mapped_req_ids, other_verif_refs, plan, plan_app_by_req,
    plan_ev_refs, plan_id, plan_ref, plan_reqs_by_id, plan_verif_by_req, req_obligations,
    requires_mvg_manifest,
):
    all_plan_and_mapped_rids = sorted(mapped_req_ids | set(plan_reqs_by_id))
    non_flow_req_ids = [
        rid
        for rid in all_plan_and_mapped_rids
        if plan_verif_by_req.get(rid, {}).get("disposition") in ("other_verification", "deferred")
    ]
    other_verif_req_ids = [
        rid
        for rid in non_flow_req_ids
        if plan_verif_by_req.get(rid, {}).get("disposition") == "other_verification"
    ]
    if (not requires_mvg_manifest) or bool(non_flow_req_ids):
        _owner._require(
            bool(plan.get("adoption_proof_refs")),
            "nonempty 3B adoption_proof_refs for legal non-Flow/deferred requirement disposition",
            plan_id,
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=plan_id,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        checked_nf_rids = sorted(mapped_req_ids or set(plan_reqs_by_id)) if not requires_mvg_manifest else non_flow_req_ids
        _validate_nonflow_applicability(_owner,
            checked_nf_rids, plan_verif_by_req, plan_app_by_req, plan_ref, plan_ev_refs,
        )
        if not requires_mvg_manifest:
            _require_independent_nonflow_evidence(_owner, other_verif_refs, plan_id, req_obligations)
        if other_verif_req_ids:
            _require_other_verification_coverage(_owner,
                other_verif_req_ids, covered_reqs_in_obls, plan_id, req_obligations,
            )
    return all_plan_and_mapped_rids


def _validate_nonflow_applicability(_owner, checked_nf_rids, plan_verif_by_req, plan_app_by_req, plan_ref, plan_ev_refs):
    for rid in checked_nf_rids:
        vrow = plan_verif_by_req.get(rid)
        arow = plan_app_by_req.get(rid)
        _owner._require(
            vrow is not None and arow is not None,
            "3B requirement_verification and applicability entries for non-Flow requirement",
            rid,
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=rid,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        assert vrow is not None and arow is not None
        _owner._require(
            vrow["disposition"] in ("other_verification", "deferred"),
            "non-Flow disposition (other_verification|deferred)",
            {"requirement_id": rid, "disposition": vrow["disposition"]},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=rid,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        _owner._require(
            _owner._is_substantive_text(arow.get("rationale")) and _owner._is_substantive_text(vrow.get("rationale")),
            "substantive non-N/A 3B applicability and requirement_verification rationale for non-Flow requirement",
            {"requirement_id": rid, "rationale": arow.get("rationale")},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=rid,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        if vrow["disposition"] == "other_verification":
            vref_key = vrow.get("verification_ref")
            _owner._require(
                _owner._is_substantive_text(vref_key) and ("other_verification", vref_key) in plan_ev_refs,
                "declared 3B other_verification evidence_source_ref",
                {"requirement_id": rid, "verification_ref": vref_key},
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                entity_id=rid,
                resume_ref=plan_ref["path"],
                return_stage="3B",
            )


def _require_independent_nonflow_evidence(_owner, other_verif_refs, plan_id, req_obligations):
    _owner._require(
        bool(other_verif_refs),
        "at least one verified genuine other_verification_ref for non-Flow exemption",
        plan_id,
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
        entity_id=plan_id,
        return_stage="5",
    )
    for ospec in req_obligations:
        if ospec["category"] == "out_of_scope_future":
            continue
        has_other = any(v["owner"] in ("other_verification", "authority") for v in ospec["verification_refs"])
        _owner._require(
            has_other,
            "genuine other_verification or authority verification_ref on non-Flow obligation",
            {"obligation_id": ospec["id"]},
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=ospec["id"],
            return_stage="5",
        )


def _require_other_verification_coverage(_owner, other_verif_req_ids, covered_reqs_in_obls, plan_id, req_obligations):
    missing_other_reqs = sorted(set(other_verif_req_ids) - covered_reqs_in_obls)
    _owner._require(
        not missing_other_reqs,
        "every other_verification requirement covered by Stage-5 obligations",
        {"uncovered_requirements": missing_other_reqs},
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=plan_id,
        return_stage="5",
    )
    for rid in other_verif_req_ids:
        covered_with_genuine = any(
            ospec["category"] != "out_of_scope_future"
            and rid in ospec["requirement_ids"]
            and any(v["owner"] in ("other_verification", "authority") for v in ospec["verification_refs"])
            for ospec in req_obligations
        )
        _owner._require(
            covered_with_genuine,
            f"at least one genuine other_verification or authority verification_ref on obligation covering {rid}",
            {"requirement_id": rid},
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=rid,
            return_stage="5",
        )
    for ospec in req_obligations:
        if ospec["category"] == "out_of_scope_future" or ospec["flow_ids"]:
            continue
        if set(ospec["requirement_ids"]) & set(other_verif_req_ids):
            has_other = any(v["owner"] in ("other_verification", "authority") for v in ospec["verification_refs"])
            _owner._require(
                has_other,
                "genuine other_verification or authority verification_ref on non-Flow obligation covering other_verification requirement",
                {"obligation_id": ospec["id"]},
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                entity_id=ospec["id"],
                return_stage="5",
            )
