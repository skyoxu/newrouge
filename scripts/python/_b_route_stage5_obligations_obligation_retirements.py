"""Stage5 obligations obligation retirements."""

from __future__ import annotations

from typing import Any


def _prepare_retirements(
    _owner, future_specs, plan_id, plan_reqs_by_id, req_obligations, request, root, seen_obl_ids,
    snapshot,
):
    validated_retirements: list[dict[str, Any]] = []
    for ret in request.get("obligation_retirements") or []:
        validated_retirements.append(
            _owner._validate_reviewed_authority_entry(root, snapshot, ret, entity_id=ret["target_id"])
        )

    def _has_retirement(kind: str, target_id: str, *, obligation_id: str | None = None) -> bool:
        for item in validated_retirements:
            if item["kind"] == kind and item["target_id"] == target_id:
                if obligation_id is None or item["obligation_id"] in (None, obligation_id):
                    return True
        return False

    # Synthesize out_of_scope_future formal obligations from impact_analysis.future_obligations
    # before Step 11 anti-weakening checks so re-running Stage 5 on a Stage-5 binding preserves them.
    plan_req_set = set(plan_reqs_by_id)
    existing_future_flows = {
        fid
        for o in req_obligations
        if o["category"] == "out_of_scope_future"
        for fid in o["flow_ids"]
    }
    synthetic_future_formal_obls: list[dict[str, Any]] = []
    synthetic_future_by_id: dict[str, dict[str, Any]] = {}
    for idx_f, fspec in enumerate(future_specs):
        fid = fspec["flow_id"]
        if fid in existing_future_flows:
            continue
        f_oid = f"OBL-FUTURE-{fid}"
        while f_oid in seen_obl_ids:
            f_oid = f"OBL-FUTURE-{fid}-{idx_f}"
        seen_obl_ids.add(f_oid)
        f_meta = {
            "stage": "5",
            "category": "out_of_scope_future",
            "task_ids": [],
            "newly_assigned_task_ids": [],
            "manifest_flow_ids": [],
            "non_catalog_flow_ids": [],
            "out_of_scope_future_flow_ids": [fid],
            "planned_test_ids": [],
            "has_new_obligation": False,
            "requires_reverification_on_done": False,
            "dedup_key": f"{plan_id}:{f_oid}",
        }
        f_obl = {
            "id": f_oid,
            "requirement_ids": sorted(set(fspec.get("requirement_ids") or []) & plan_req_set),
            "flow_ids": [],
            "test_ids": [],
            "responsibility": f"{fspec['reason'].strip()} | {_owner.STAGE5_OBL_PREFIX}{_owner._compact_json(f_meta)}",
            "verification_refs": [],
        }
        synthetic_future_formal_obls.append(f_obl)
        synthetic_future_by_id[f_oid] = f_obl

    def _effective_obl_flows(obl_doc: dict[str, Any] | None) -> set[str]:
        if obl_doc is None:
            return set()
        _plain, s5_meta = _owner._parse_stage5_obl_meta(obl_doc.get("responsibility", ""))
        return (
            set(obl_doc.get("flow_ids", []))
            | set(s5_meta.get("non_catalog_flow_ids", []))
            | set(s5_meta.get("out_of_scope_future_flow_ids", []))
        )
    return (
        _effective_obl_flows, _has_retirement, plan_req_set, synthetic_future_by_id,
        synthetic_future_formal_obls, validated_retirements,
    )


def _record_retirements(_owner, other_verif_refs, other_verif_seen, validated_retirements):
    public_retirements: list[dict[str, Any]] = []
    for item in validated_retirements:
        auth_oref = item["authority_owned_ref"]
        auth_key = _owner.codec.canonical_digest(auth_oref)
        if auth_key not in other_verif_seen:
            other_verif_seen.add(auth_key)
            other_verif_refs.append(_owner.deepcopy(auth_oref))
        public_retirements.append({k: v for k, v in item.items() if k != "authority_owned_ref"})
    return public_retirements


def _verify_semantic_counts(_owner, covered_tests_in_obls, plan, plan_id, request):
    unique_req_count = len({r["requirement_id"] for r in plan["requirement_verification"]})
    unique_route_count = len({(r["requirement_id"], r["flow_id"]) for r in plan["requirement_route_memberships"]})
    unique_evidence_count = len({(r["requirement_id"], r["evidence_id"]) for r in plan["requirement_evidence"]})
    unique_test_count = len(covered_tests_in_obls)
    reported = request.get("reported_counts")
    if type(reported) is dict:
        for key, actual_count in (
            ("unique_requirements", unique_req_count),
            ("unique_routes", unique_route_count),
            ("unique_evidence", unique_evidence_count),
            ("unique_tests", unique_test_count),
        ):
            if key in reported and reported[key] != actual_count:
                _owner._fail(
                    _owner.codec.ReasonCode.MAPPING_MISMATCH,
                    f"deduplicated {key} == {actual_count} (double counting forbidden)",
                    {"field": key, "reported": reported[key], "actual_deduplicated": actual_count},
                    entity_id=plan_id,
                    return_stage="5",
                )


def _verify_prior_evidence_conservation(
    _owner, _has_retirement, all_plan_and_mapped_rids, bound_manifests, other_verif_refs,
    plan_verif_by_req, prior_binding,
):
    new_manifest_paths = set(bound_manifests)
    for old_mref in prior_binding.get("manifest_refs", []):
        old_m_path = old_mref["ref"].partition("#")[0]
        if old_m_path not in new_manifest_paths:
            _owner._require(
                _has_retirement("remove_manifest_ref", old_m_path),
                f"reviewed specification authority_ref to remove manifest_ref {old_m_path}",
                {"removed_manifest_ref": old_m_path},
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=old_m_path,
                return_stage="5",
            )
    new_other_ref_strings = {r["ref"] for r in other_verif_refs}
    for old_oref in prior_binding.get("other_verification_refs", []):
        if old_oref["ref"] not in new_other_ref_strings:
            _owner._require(
                _has_retirement("remove_verification_ref", old_oref["ref"]),
                f"reviewed specification authority_ref to remove other_verification_ref {old_oref['ref']}",
                {"removed_other_verification_ref": old_oref["ref"]},
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=old_oref["ref"],
                return_stage="5",
            )
    for rid in all_plan_and_mapped_rids:
        vrow = plan_verif_by_req.get(rid)
        if vrow and vrow["disposition"] == "other_verification":
            vref_str = vrow["verification_ref"]
            if vref_str not in new_other_ref_strings:
                _owner._require(
                    _has_retirement("remove_verification_ref", vref_str),
                    f"3B required other_verification_ref {vref_str} retained or retired with reviewed authority",
                    {"requirement_id": rid, "missing_other_verification_ref": vref_str},
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=rid,
                    return_stage="5",
                )
