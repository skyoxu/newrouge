"""Selector recovery original artifact shape."""

from __future__ import annotations


def retained_shape(_owner, state):
    """Closed twelve-call metadata only; actual admission came from the capture."""
    ledger, current = state["capability_selection"], state["capability_selection"]["current"]
    desc = state["planning_runtime"]
    _owner.require(state["run_id"] == "m4" and state["input_stage"] == "3b"
            and desc["planner"] == "mvg" and desc["profile"] == "3b-mvg-v1"
            and _owner.same(desc["limits"], {"request_limit": 192}) and _owner._integer(state["mvg.run_invocation_limit"], 192),
            "original_mvg_profile")
    expected = [("candidate-1", "generate", 1, False), ("candidate-1", "generate", 2, True),
                ("candidate-1", "repair", 3, False), ("candidate-1", "repair", 4, True),
                ("candidate-1", "semantic", 5, False), ("candidate-2", "generate", 1, False),
                ("candidate-2", "generate", 2, True), ("candidate-2", "generate", 3, True),
                ("candidate-2", "semantic", 4, False), ("candidate-3", "generate", 1, False),
                ("candidate-3", "generate", 2, True), ("candidate-3", "semantic", 3, False)]
    calls = ledger["calls"]
    _owner.require(_owner._integer(ledger["total_invocations"], 12) and len(calls) == 12
            and _owner.same(ledger["lineage_invocations"], {"candidate-1": 5, "candidate-2": 4, "candidate-3": 3}),
            "original_paid_twelve")
    for number, (row, item) in enumerate(zip(calls, expected), 1):
        request = row["request_identity"]
        _owner.require(_owner._integer(row["number"], number) and row["reservation_id"] == f"m4:dispatch:{number}"
                and _owner.same([row["candidate"], row["phase"], request["attempt"], request.get("synthesis", False)], list(item))
                and _owner._integer(row["generation"], 1) and _owner._integer(row["execution"], 1)
                and row["outcome"]["status"] == "completed", "original_completed_row")
    _owner.require(ledger["terminal"] is True and ledger["selected"] == []
            and state["phase"] == "selection-blocked" and state["selection_status"] == "blocked"
            and _owner._integer(current["order_index"], 0) and _owner._integer(current["execution"], 1)
            and current["stage"] == "selection-preparing" and current["selection_attempts"] == [], "known_unreserved_selector")
    detail = ("runner_context_budget_exceeded:estimated_input_tokens=114776;continuation_reserve=0;limit=96000;"
              "complete_request_chars=392053;complete_request_bytes=392053;token_counter=max(o200k_base,cl100k_base)+10_percent")
    _owner.require(state["selection_block_reason"] == detail and current["preparation_error"] == {
            "code": "selection_preparation_failed", "error_type": "runner_execution_failed", "detail": detail},
            "original_capacity_error")
    _owner.require(current["aliases"] == {"A": "candidate-2", "B": "candidate-3", "C": "candidate-1"}
            and set(current["admissions"]) == {"candidate-1", "candidate-2", "candidate-3"}, "original_alias_domain")
    for slot, count in (("candidate-1", 5), ("candidate-2", 4), ("candidate-3", 3)):
        admission = current["admissions"][slot]
        _owner.require(admission["status"] == "admitted" and _owner._integer(admission["total_invocations"], count)
                and admission["retryable"] is False and admission["append_terminal"] is False, "original_admission_shape")
    _owner.require(_owner.same(state["b_route_campaign_funding"], {"schema_version": "newrouge.story25-native-funding.v1",
                "paid_or_unknown_before_run": 66, "campaign_limit": 290, "subsequent_full_reservation": 0,
                "maximum_native_charges": 224, "released": 0}) and _owner._number(state["active_elapsed_seconds"]), "funding_or_clock")
