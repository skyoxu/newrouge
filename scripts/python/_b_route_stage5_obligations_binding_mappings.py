"""Stage5 obligations binding mappings."""

from __future__ import annotations

from typing import Any


def _build_mappings_and_refs(_owner, bound_manifest_refs, obls_by_tid, other_verif_refs, prior_binding):
    new_task_mappings: list[dict[str, Any]] = []
    for prior_m in sorted(prior_binding["task_mappings"], key=lambda r: r["task_id"]):
        tid = prior_m["task_id"]
        new_oids = sorted({o["id"] for o in obls_by_tid[tid]})
        new_m = _owner.deepcopy(prior_m)
        new_m["obligation_ids"] = new_oids
        new_task_mappings.append(new_m)

    # Deduplicate manifest_refs & other_verification_refs cleanly.
    unique_manifest_refs = list(
        {_owner.codec.canonical_digest(r): r for r in bound_manifest_refs}.values()
    )
    unique_manifest_refs.sort(key=lambda r: (r["ref"], _owner.codec.canonical_digest(r)))
    unique_other_refs = list(
        {_owner.codec.canonical_digest(r): r for r in other_verif_refs}.values()
    )
    unique_other_refs.sort(key=lambda r: (r["owner"], r["ref"], _owner.codec.canonical_digest(r)))
    return new_task_mappings, unique_manifest_refs, unique_other_refs


def _build_formal_obligations(
    _owner, bound_manifest_flows, catalog_flow_ids, obl_reverify_info, plan_flow_to_manifest_flow,
    plan_id, plan_req_set, prior_obls_by_id, public_retirements, req_obligations,
    requires_mvg_manifest, synthetic_future_formal_obls,
):
    covered_manifest_flow_set = set(bound_manifest_flows)

    req_obl_id_set = {o["id"] for o in req_obligations}
    retirements_by_oid: dict[str, list[dict[str, Any]]] = {}
    for ritem in public_retirements:
        target_oid = ritem.get("obligation_id")
        if target_oid in req_obl_id_set:
            retirements_by_oid.setdefault(target_oid, []).append(ritem)
        else:
            retirements_by_oid.setdefault(req_obligations[0]["id"], []).append(ritem)

    formal_obligations: list[dict[str, Any]] = []
    for ospec in req_obligations:
        oid = ospec["id"]
        cat = ospec["category"]
        # Formal obligation requirement_ids/flow_ids MUST stay subsets of plan.requirements & covered catalog flows.
        formal_req_ids = sorted(set(ospec["requirement_ids"]) & plan_req_set)
        if cat == "out_of_scope_future":
            formal_flow_ids: list[str] = []
        else:
            formal_flow_ids = sorted(
                fid for fid in set(ospec["flow_ids"])
                if fid in catalog_flow_ids and (fid in covered_manifest_flow_set or fid in plan_flow_to_manifest_flow)
            )
        extra_flows = sorted(set(ospec["flow_ids"]) - set(formal_flow_ids))
        prior_o = prior_obls_by_id.get(oid)
        is_new_obl, newly_assigned_tids, planned_tests = obl_reverify_info[oid]
        stage5_meta: dict[str, Any] = {
            "stage": "5",
            "category": cat,
            "task_ids": sorted(set(ospec["task_ids"])),
            "newly_assigned_task_ids": newly_assigned_tids,
            "manifest_flow_ids": sorted(set(ospec["flow_ids"]) & covered_manifest_flow_set),
            "non_catalog_flow_ids": extra_flows if cat != "out_of_scope_future" else [],
            "out_of_scope_future_flow_ids": extra_flows if cat == "out_of_scope_future" else [],
            "planned_test_ids": planned_tests,
            "has_new_obligation": is_new_obl,
            "requires_reverification_on_done": bool(is_new_obl or planned_tests),
            "dedup_key": f"{plan_id}:{oid}",
        }
        if plan_flow_to_manifest_flow and (set(ospec["flow_ids"]) & set(plan_flow_to_manifest_flow)):
            stage5_meta["flow_manifest_aliases"] = {
                k: v for k, v in sorted(plan_flow_to_manifest_flow.items()) if k in ospec["flow_ids"]
            }
        if oid in retirements_by_oid:
            stage5_meta["retired_items"] = retirements_by_oid[oid]
        if not requires_mvg_manifest:
            stage5_meta["non_flow_exempt"] = True
            stage5_meta["exemption_basis"] = "3b_applicability"

        plain_resp, _old_s5 = _owner._parse_stage5_obl_meta(ospec["responsibility"])
        # Preserve exact STAGE4_OBL_PREFIX suffix from prior_binding at the END of responsibility
        # so ch4_binding.extract_stage4_semantics and Story 3.5 stage4_semantics stay invariant!
        prior_s4_raw: str | None = None
        if prior_o is not None:
            _prefix_part, prior_s4_raw = _owner._split_stage4_suffix(prior_o.get("responsibility", ""))
        if prior_s4_raw is not None:
            responsibility = f"{plain_resp} | {_owner.STAGE5_OBL_PREFIX}{_owner._compact_json(stage5_meta)} | {_owner.STAGE4_OBL_PREFIX}{prior_s4_raw}"
        else:
            responsibility = f"{plain_resp} | {_owner.STAGE5_OBL_PREFIX}{_owner._compact_json(stage5_meta)}"

        formal_obligations.append(
            {
                "id": oid,
                "requirement_ids": formal_req_ids,
                "flow_ids": formal_flow_ids,
                "test_ids": sorted(set(ospec["test_ids"])),
                "responsibility": responsibility,
                "verification_refs": _owner.deepcopy(ospec["verification_refs"]),
            }
        )

    # Append synthetic future_obligations already constructed prior to Step 11.
    formal_obligations.extend(synthetic_future_formal_obls)
    return formal_obligations
