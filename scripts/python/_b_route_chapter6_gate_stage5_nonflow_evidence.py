"""Chapter6 gate stage5 nonflow evidence."""

from __future__ import annotations


def _verify_gate_other_verification(
    _owner, root_path, other_rows, app_by_req, entity_id, _pref, bref, other_verif_refs_for_plan,
    sealed_digests,
):
    for rid, vrow in other_rows:
        arow = app_by_req.get(rid) or {}
        rationale = arow.get("rationale") or vrow.get("rationale")
        if not _owner.stage5_obls._is_substantive_text(rationale):
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=entity_id,
                expected={"non_flow_applicability_rationale": "substantive", "return_stage": "3B"},
                actual={"requirement_id": rid, "rationale": rationale, "return_stage": "3B"},
                resume_ref=_pref["path"],
            )
        ov_refs = list(arow.get("other_verification_refs") or []) or other_verif_refs_for_plan
        if not ov_refs:
            _owner._fail(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected={"other_verification_refs": "nonempty live files", "return_stage": "5"},
                actual={"requirement_id": rid, "other_verification_refs": 0, "return_stage": "5"},
                resume_ref=bref["path"],
            )
        for oref in ov_refs:
            _owner.ch5_b._read_owned_ref_bytes(
                root_path,
                oref,
                sealed_digests=sealed_digests,
                allow_sealed_logs=False,
                entity_id=entity_id,
                return_stage="5",
            )


def _verify_gate_legal_nonflow_plan(
    _owner, root_path, pdoc, pid, _pref, entity_id, sealed_digests, disps, other_rows,
    deferred_rows, bref, app_by_req,
):
    adoption_proofs = list(pdoc.get("adoption_proof_refs") or [])
    if not adoption_proofs:
        _owner._fail(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"adoption_proof_refs": "nonempty for non-Flow", "return_stage": "3B"},
            actual={"plan_id": pid, "adoption_proof_refs": 0, "return_stage": "3B"},
            resume_ref=_pref["path"],
        )
    for proof_ref in adoption_proofs:
        _owner.ch5_b._read_owned_ref_bytes(
            root_path,
            proof_ref,
            sealed_digests=sealed_digests,
            allow_sealed_logs=True,
            entity_id=entity_id,
            return_stage="3B",
        )
    allowed_non_flow = {"other_verification", "deferred"}
    if (
        not disps
        or any(vrow.get("disposition") not in allowed_non_flow for vrow in disps.values())
        or not (other_rows or deferred_rows)
    ):
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"valid_non_flow_dispositions": sorted(allowed_non_flow), "return_stage": "5"},
            actual={"plan_id": pid, "dispositions": sorted(str(v.get("disposition")) for v in disps.values()), "return_stage": "5"},
            resume_ref=bref["path"],
        )
    for rid, vrow in deferred_rows:
        arow = app_by_req.get(rid) or {}
        rationale = arow.get("rationale") or vrow.get("rationale")
        if not _owner.stage5_obls._is_substantive_text(rationale):
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=entity_id,
                expected={"deferred_applicability_rationale": "substantive", "return_stage": "3B"},
                actual={"requirement_id": rid, "rationale": rationale, "return_stage": "3B"},
                resume_ref=_pref["path"],
            )
