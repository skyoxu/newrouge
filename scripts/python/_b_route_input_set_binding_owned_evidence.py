"""Input set binding owned evidence."""

from __future__ import annotations


def _observe_binding_object_refs(
    _owner,
    task_id,
    bdoc,
    extra_contract_refs,
    extra_overlay_refs,
    extra_adr_refs,
    observations,
    sealed_digests,
    is_committed,
    items,
    sealed_log_paths,
    entity_id,
    candidate_overlay,
):
    for obj in bdoc["implementation_objects"]:
        if task_id not in obj["responsible_task_ids"]:
            continue
        tref = obj.get("target_ref")
        if type(tref) is dict:
            owner = tref["owner"]
            if owner == "contract":
                extra_contract_refs.append(tref["ref"])
            elif owner == "overlay":
                extra_overlay_refs.append(tref["ref"])
            elif owner == "adr":
                extra_adr_refs.append(tref["ref"])
            else:
                _owner._observe_owned_ref_items(
                    tref,
                    observations=observations,
                    sealed_digests=sealed_digests,
                    allow_sealed_logs=is_committed,
                    category=f"binding_target:{owner}",
                    return_stage="4",
                    committed=is_committed,
                    items=items,
                    sealed_log_paths=sealed_log_paths,
                    entity_id=entity_id,
                    candidate_overlay=candidate_overlay if not is_committed else None,
                )


def _observe_binding_obligation_refs(
    _owner,
    pid,
    bdoc,
    mapping,
    binding_flows_by_plan,
    applicable_flows_from_bindings,
    applicable_reqs_from_bindings,
    applicable_reqs_by_plan,
    manifest_refs_collected,
    other_verif_refs_collected,
    is_committed,
    extra_contract_refs,
    extra_overlay_refs,
    extra_adr_refs,
    observations,
    sealed_digests,
    items,
    sealed_log_paths,
    entity_id,
    candidate_overlay,
):
    obl_by_id = {o["id"]: o for o in bdoc["obligations"]}
    for obl_id in mapping["obligation_ids"]:
        obl = obl_by_id[obl_id]
        s5_non_cat_flows = _owner._parse_stage5_non_catalog_flows(obl.get("responsibility", ""))
        binding_flows_by_plan.setdefault(pid, set()).update(obl["flow_ids"])
        binding_flows_by_plan.setdefault(pid, set()).update(s5_non_cat_flows)
        applicable_flows_from_bindings.update(obl["flow_ids"])
        applicable_flows_from_bindings.update(s5_non_cat_flows)
        applicable_reqs_from_bindings.update(obl["requirement_ids"])
        applicable_reqs_by_plan.setdefault(pid, set()).update(obl["requirement_ids"])
        for vref in obl.get("verification_refs", []):
            v_owner = vref["owner"]
            if v_owner == "manifest":
                manifest_refs_collected.append((pid, vref, is_committed))
            elif v_owner == "other_verification":
                other_verif_refs_collected.append((vref, is_committed))
            elif v_owner == "contract":
                extra_contract_refs.append(vref["ref"])
            elif v_owner == "overlay":
                extra_overlay_refs.append(vref["ref"])
            elif v_owner == "adr":
                extra_adr_refs.append(vref["ref"])
            else:
                _owner._observe_owned_ref_items(
                    vref,
                    observations=observations,
                    sealed_digests=sealed_digests,
                    allow_sealed_logs=is_committed,
                    category="verification_evidence",
                    return_stage="5",
                    committed=is_committed,
                    items=items,
                    sealed_log_paths=sealed_log_paths,
                    entity_id=entity_id,
                    candidate_overlay=candidate_overlay if not is_committed else None,
                )

    for mref in bdoc.get("manifest_refs", []):
        manifest_refs_collected.append((pid, mref, is_committed))
    for oref in bdoc.get("other_verification_refs", []):
        other_verif_refs_collected.append((oref, is_committed))
