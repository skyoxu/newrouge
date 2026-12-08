"""Stage5 obligations conserve prior obligations."""

from __future__ import annotations


def _verify_prior_obligation_conservation(
    _owner, _effective_obl_flows, _has_retirement, bound_manifest_tests, plan, prior_binding,
    req_obligations, synthetic_future_by_id,
):
    plan_prose_verification_targets = {
        str(vt)
        for flw in plan.get("definitions", {}).get("flows", [])
        for vt in flw.get("verification_targets", [])
        if isinstance(vt, str)
    }
    prior_obls_by_id = {o["id"]: o for o in prior_binding.get("obligations", [])}
    new_obls_by_id = {**{o["id"]: o for o in req_obligations}, **synthetic_future_by_id}
    # Check removed prior obligations, tests, requirements, flows (including STAGE5_OBL_PREFIX flows), verification_refs.
    for p_oid, p_obl in prior_obls_by_id.items():
        if p_oid not in new_obls_by_id:
            _owner._require(
                _has_retirement("retire_obligation", p_oid),
                f"reviewed specification authority_ref to retire prior obligation {p_oid}",
                {"retired_obligation_id": p_oid},
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=p_oid,
                return_stage="5",
            )
            continue
        n_obl = new_obls_by_id[p_oid]
        for old_t in p_obl.get("test_ids", []):
            if old_t not in n_obl["test_ids"]:
                if (
                    prior_binding.get("stage") != "5"
                    and old_t in plan_prose_verification_targets
                    and old_t not in bound_manifest_tests
                    and bool(n_obl["test_ids"])
                ):
                    continue
                _owner._require(
                    _has_retirement("remove_test", old_t, obligation_id=p_oid),
                    f"reviewed specification authority_ref to remove test {old_t} from {p_oid}",
                    {"obligation_id": p_oid, "removed_test_id": old_t},
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=p_oid,
                    return_stage="5",
                )
        for old_r in p_obl.get("requirement_ids", []):
            if old_r not in n_obl["requirement_ids"]:
                _owner._require(
                    _has_retirement("remove_requirement", old_r, obligation_id=p_oid),
                    f"reviewed specification authority_ref to remove requirement {old_r} from {p_oid}",
                    {"obligation_id": p_oid, "removed_requirement_id": old_r},
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=p_oid,
                    return_stage="5",
                )
        prior_eff_flows = _effective_obl_flows(p_obl)
        new_eff_flows = (
            _effective_obl_flows(n_obl)
            if p_oid in synthetic_future_by_id
            else set(n_obl["flow_ids"])
        )
        for old_f in sorted(prior_eff_flows):
            if old_f not in new_eff_flows:
                _owner._require(
                    _has_retirement("remove_flow", old_f, obligation_id=p_oid),
                    f"reviewed specification authority_ref to remove flow {old_f} from {p_oid}",
                    {"obligation_id": p_oid, "removed_flow_id": old_f},
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=p_oid,
                    return_stage="5",
                )
        new_vref_keys = {v["ref"] for v in n_obl["verification_refs"]}
        for old_v in p_obl.get("verification_refs", []):
            if old_v["ref"] not in new_vref_keys:
                _owner._require(
                    _has_retirement("remove_verification_ref", old_v["ref"], obligation_id=p_oid),
                    f"reviewed specification authority_ref to remove verification_ref {old_v['ref']} from {p_oid}",
                    {"obligation_id": p_oid, "removed_verification_ref": old_v["ref"]},
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=p_oid,
                    return_stage="5",
                )
    return prior_obls_by_id
