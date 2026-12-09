"""Task preview preview requirements."""

from __future__ import annotations

from typing import Any


def _inventory_flow_obligations(
    _owner, flows_by_id, req_by_id, plan, evidence_refs_by_locator, flow_obligation_id,
    flow_plan_reqs_map, obligations,
):
    for fid in sorted(flows_by_id):
        flow = flows_by_id[fid]
        flow_reqs = sorted(set(flow["requirement_ids"]) & set(req_by_id))
        flow_plan_reqs_map[fid] = flow_reqs
        obl_id = f"obl:flow:{fid}"
        flow_obligation_id[fid] = obl_id
        # Collect evidence OwnedRefs tied to this flow.
        ver_refs = []
        for ev in plan.get("requirement_evidence", []):
            if fid in ev.get("flow_ids", []):
                owners = ("implementation_reference", "contract") if ev["kind"] == "implementation_reference" else (ev["kind"],)
                for owner in owners:
                    if (owner, ev["source_ref"]) in evidence_refs_by_locator:
                        ver_refs.append(evidence_refs_by_locator[(owner, ev["source_ref"])])
        obligations.append(
            {
                "id": obl_id,
                "requirement_ids": flow_reqs,
                "flow_ids": [fid],
                "test_ids": sorted(set(flow.get("verification_targets", []))),
                "responsibility": flow["observable_result"],
                "verification_refs": _owner._dedupe_owned_refs(ver_refs),
            }
        )


def _inventory_other_verification_obligations(
    _owner, ver_by_id, app_by_id, evidence_refs_by_locator, obligations, other_ver_obligation_id,
    deferred_items, other_verification_refs,
):
    other_verification_items: list[dict[str, Any]] = []
    for rid in sorted(ver_by_id):
        vrow = ver_by_id[rid]
        disp = vrow["disposition"]
        if disp == "other_verification":
            obl_id = f"obl:other:{rid}"
            other_ver_obligation_id[rid] = obl_id
            refs = list(app_by_id.get(rid, {}).get("other_verification_refs", []))
            if vrow.get("verification_ref") and ("other_verification", vrow["verification_ref"]) in evidence_refs_by_locator:
                refs.append(evidence_refs_by_locator[("other_verification", vrow["verification_ref"])])
            deduped = _owner._dedupe_owned_refs(refs)
            other_verification_refs.extend(deduped)
            obligations.append(
                {
                    "id": obl_id,
                    "requirement_ids": [rid],
                    "flow_ids": [],
                    "test_ids": [],
                    "responsibility": vrow["rationale"],
                    "verification_refs": deduped,
                }
            )
            other_verification_items.append(
                {
                    "requirement_id": rid,
                    "sink_id": vrow["sink_id"],
                    "verification_ref": vrow["verification_ref"],
                    "rationale": vrow["rationale"],
                    "obligation_id": obl_id,
                    "fabricated_flow": False,
                    "other_verification_refs": deduped,
                }
            )
        elif disp == "deferred":
            deferred_items.append(
                {
                    "requirement_id": rid,
                    "authority_ref": vrow["authority_ref"],
                    "rationale": vrow["rationale"],
                    "executing": False,
                    "satisfied": False,
                    "fabricated_flow": False,
                }
            )

    other_verification_refs = _owner._dedupe_owned_refs(other_verification_refs)
    return other_verification_items, other_verification_refs


def _inventory_committed_requirements(_owner, plan, dispositions, flows_by_id):
    plan_id = plan["plan_id"]
    req_by_id = dispositions["requirements"]
    ver_by_id = dispositions["verifications"]
    app_by_id = dispositions["applicability"]
    evidence_refs_by_locator = {
        (row["owner"], row["ref"]): row for row in plan.get("evidence_source_refs", [])
    }
    impl_def_req_ids: set[str] = set()
    for plural in ("commands", "states"):
        for item in plan["definitions"].get(plural, []):
            impl_def_req_ids.update(item.get("requirement_ids", []))

    # 1. Build obligations from Flows (local + external shared) and other_verification (never fake Flows!).
    obligations: list[dict[str, Any]] = []
    flow_obligation_id: dict[str, str] = {}
    flow_plan_reqs_map: dict[str, list[str]] = {}
    other_ver_obligation_id: dict[str, str] = {}
    other_verification_refs: list[dict[str, Any]] = []
    deferred_items: list[dict[str, Any]] = []
    non_task_sinks_inventory: list[dict[str, Any]] = []

    for rid in sorted(req_by_id):
        req = req_by_id[rid]
        if req.get("non_task_sinks"):
            non_task_sinks_inventory.append(
                {
                    "requirement_id": rid,
                    "non_task_sinks": list(req["non_task_sinks"]),
                    "disposition": ver_by_id[rid]["disposition"],
                }
            )
    _inventory_flow_obligations(_owner,
        flows_by_id, req_by_id, plan, evidence_refs_by_locator, flow_obligation_id, flow_plan_reqs_map, obligations,
    )
    other_verification_items, other_verification_refs = _inventory_other_verification_obligations(_owner,
        ver_by_id, app_by_id, evidence_refs_by_locator, obligations, other_ver_obligation_id, deferred_items, other_verification_refs,
    )
    return (plan_id, req_by_id, ver_by_id, impl_def_req_ids, obligations, flow_obligation_id,
            flow_plan_reqs_map, other_ver_obligation_id, other_verification_items, other_verification_refs,
            deferred_items, non_task_sinks_inventory)
