"""Segmented journal ledger accounting."""

from __future__ import annotations


def _ledger_budget(_owner, state, plan, witness):
    """Read the original authority; never an auxiliary counter or a fresh quota."""
    ledger = state["capability_selection"]
    calls = ledger["calls"]
    _owner.require(type(calls) is list and _owner._integer(ledger["total_invocations"])
            and ledger["total_invocations"] == len(calls), "native_ledger_counter")
    for number, row in enumerate(calls, 1):
        _owner.require(type(row) is dict and type(row.get("number")) is int and row["number"] == number
                and row.get("reservation_id") == plan["run_id"] + ":dispatch:" + str(number), "native_reservation_sequence")
        identity = row.get("request_identity", {})
        _owner.require(identity.get("protocol") == plan["protocol"] and identity.get("plan_digest") == plan["plan_digest"]
                and number <= len(plan["nodes"]) and identity.get("node_id") == plan["nodes"][number - 1]["node_id"],
                "native_packet_order_or_mixed_plan")
        node = plan["nodes"][number - 1]
        mapping = witness["candidate_lineages"]
        _owner.require(all(label in mapping for label in node["candidate_labels"]), "original_lineage_mapping_missing")
        charged = [] if node["phase"] == "selection" else sorted({mapping[label] for label in node["candidate_labels"]})
        _owner.require(row.get("phase") == node["phase"] and identity.get("phase") == node["phase"]
                and row.get("candidate_labels") == node["candidate_labels"] and row.get("lineage_ids") == charged
                and row.get("candidate") == (charged[0] if len(charged) == 1 else None), "native_lineage_charge_changed")
    funding = witness["funding"]
    declared = state["b_route_campaign_funding"]
    for key in ("paid_or_unknown_before_run", "campaign_limit", "subsequent_full_reservation",
                "maximum_native_charges", "released", "retained_profile_calls"):
        _owner.require(_owner._integer(funding.get(key)), "native_funding_integer:" + key)
    _owner.require(funding["campaign_limit"] == 290 and funding["released"] == 0, "campaign_liability_or_refund")
    _owner.require(type(declared) is dict and all(_owner._integer(declared.get(key)) for key in
            ("paid_or_unknown_before_run", "campaign_limit", "subsequent_full_reservation", "maximum_native_charges", "released"))
            and declared["campaign_limit"] == 290 and declared["released"] == 0
            and funding["paid_or_unknown_before_run"] >= declared["paid_or_unknown_before_run"]
            and funding["retained_profile_calls"] >= declared.get("retained_profile_calls", 0),
            "original_declared_funding_cannot_be_released")
    limit = 96 if plan["planner"] == "capability" else 192
    _owner.require(type(witness["native_limit"]) is int and witness["native_limit"] == plan["budget"]["native_limit"] == limit
            and type(state["mvg.run_invocation_limit"]) is int and state["mvg.run_invocation_limit"] == limit,
            "original_profile_limit")
    costs = ledger["lineage_invocations"]
    expected = {candidate: sum(candidate in row.get("lineage_ids", [row.get("candidate")]) for row in calls)
                for candidate in set(witness["candidate_lineages"].values())}
    _owner.require(type(costs) is dict and _owner._same(costs, expected)
            and all(type(v) is int and 0 <= v <= 64 for v in costs.values()), "original_lineage_counter")
    retained_lineages = funding.get("retained_lineage_calls")
    _owner.require(type(retained_lineages) is dict and all(type(k) is str and _owner._integer(v) for k, v in retained_lineages.items()),
            "retained_lineage_charge_evidence_required")
    for lineage, count in costs.items():
        future = sum(node["phase"] != "selection" and lineage in
                     {witness["candidate_lineages"][label] for label in node["candidate_labels"]}
                     for node in plan["nodes"][len(calls):])
        _owner.require(retained_lineages.get(lineage, 0) + count + future <= 64, "cannot_fund_original_lineage_plan")
    remaining = min(limit - funding["retained_profile_calls"] - len(calls),
                    funding["maximum_native_charges"] - len(calls),
                    declared["maximum_native_charges"] - len(calls),
                    290 - funding["paid_or_unknown_before_run"] - len(calls) - funding["subsequent_full_reservation"],
                    290 - declared["paid_or_unknown_before_run"] - len(calls) - declared["subsequent_full_reservation"])
    _owner.require(remaining >= 0, "original_budget_exhausted")
    return {"native_reserved_calls": len(calls), "retained_profile_calls": funding["retained_profile_calls"],
            "campaign_paid_or_unknown": funding["paid_or_unknown_before_run"] + len(calls),
            "remaining_reservable_calls": remaining, "released": 0}
