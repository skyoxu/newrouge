"""Mvg synthesis recovery retained synthesis controls."""

from __future__ import annotations

from pathlib import Path


def retained_shape(_owner, state, append):
    """Exact known schema rejection, not an arbitrary failed/unknown proposal."""
    ledger = state["capability_selection"]
    calls = ledger["calls"]
    desc = state["planning_runtime"]
    _owner.require(state["run_id"] == "m4" and state["input_stage"] == "3b"
            and desc["planner"] == "mvg" and desc["profile"] == "3b-mvg-v1"
            and _owner.same(desc["limits"], {"request_limit": 192})
            and _owner._integer(state["mvg.run_invocation_limit"], 192), "run_or_native_limits")
    expected = [("candidate-1", "generate", 1, False), ("candidate-1", "generate", 2, True),
                ("candidate-1", "repair", 3, False), ("candidate-1", "repair", 4, True),
                ("candidate-1", "semantic", 5, False), ("candidate-2", "generate", 1, False),
                ("candidate-2", "generate", 2, True)]
    _owner.require(type(ledger["total_invocations"]) is int and ledger["total_invocations"] == len(calls) == 7
            and _owner.same(ledger["lineage_invocations"], {"candidate-1": 5, "candidate-2": 2, "candidate-3": 0}),
            "paid_seven_prefix")
    for number, (row, expected_row) in enumerate(zip(calls, expected), 1):
        request = row["request_identity"]
        _owner.require(_owner._integer(row["number"], number) and row["reservation_id"] == f"m4:dispatch:{number}"
                and _owner.same([row["candidate"], row["phase"], request["attempt"], request["synthesis"]], list(expected_row))
                and _owner._integer(row["generation"], 1) and _owner._integer(row["execution"], 1)
                and row["outcome"]["status"] == "completed"
                and _owner._number(row["outcome"]["active_elapsed_seconds"]), "paid_row_identity")
    _owner.require(_owner._number(state["active_elapsed_seconds"])
            and state["active_elapsed_seconds"] >= sum(row["outcome"]["active_elapsed_seconds"] for row in calls),
            "clock_changed")
    _owner.require(ledger["terminal"] is True and ledger["selected"] == []
            and state["selection_status"] == "blocked"
            and state["selection_block_reason"] == "selection_blocked_insufficient_admitted_candidates",
            "terminal_identity")
    current = ledger["current"]
    _owner.require(_owner._integer(current["order_index"], 0) and _owner._integer(current["execution"], 1)
            and current["selection_attempts"] == []
            and set(current["admissions"]) == {"candidate-1", "candidate-2"}, "pending_scope")
    for slot, status, count, terminal in [("candidate-1", "admitted", 5, False), ("candidate-2", "blocked", 2, True)]:
        admission = current["admissions"][slot]
        _owner.require(admission["status"] == status and _owner._integer(admission["total_invocations"], count)
                and admission["append_terminal"] is terminal and admission["retryable"] is False
                and _owner._integer(admission.get("generation", 1), 1) and _owner._integer(admission.get("execution", 1), 1), "admission_identity")
    local = append["current"]
    _owner.require(append["status"] == "blocked" and _owner._integer(append["total_invocations"], 2) and len(append["calls"]) == 2
            and append["completed"] == append["records"] == []
            and _owner._integer(local["context"], 1) and local["issue"] is None and local["proposal"] is None
            and local["delta"] is None and local["issue_attempts"] == {}, "local_original_state")
    _owner.require([row["reservation_id"] for row in append["calls"]] == ["m4:dispatch:6", "m4:dispatch:7"]
            and _owner.same([row["number"] for row in append["calls"]], [1, 2])
            and [row["phase"] for row in append["calls"]] == ["generate", "generate"], "local_paid_prefix")
    _owner.require(append["errors"] == [{"code": "append_execution_failure", "stage": "generate",
                                   "error_type": "runner_execution_failed", "detail": "schema_validation_failed"}],
            "known_schema_execution_rejection")
    _owner.require(_owner.same(state["b_route_campaign_funding"], {"schema_version": "newrouge.story25-native-funding.v1",
                "paid_or_unknown_before_run": 66, "campaign_limit": 290, "subsequent_full_reservation": 0,
                "maximum_native_charges": 224, "released": 0}), "original_funding")


def _root_snapshot(_owner, root):
    raw = _owner.codec.read_reference_bytes(Path(root).resolve().parent, _owner.ROOT_MANIFEST_REF)
    _owner.require(_owner.codec.raw_digest(raw) == _owner.ROOT_MANIFEST_DIGEST, "root_snapshot_changed")
    return _owner.codec.strict_json_loads(raw)


def _root_controls(_owner, root, observation):
    """Read literal-pinned original files; a caller's statement is never proof."""
    _owner.require(bool(_owner.ROOT_CONTROL_PINS) and set(_owner.ROOT_CONTROL_PINS) == set(_owner.ROOT_CONTROL_REFS),
            "root_literal_controls_not_frozen")
    _owner._root_snapshot(root)
    values = {}
    for name, reference in _owner.ROOT_CONTROL_REFS.items():
        raw = _owner.codec.read_reference_bytes(root, reference)
        _owner.require(_owner.codec.raw_digest(raw) == _owner.ROOT_CONTROL_PINS[name], "original_control_changed:" + name)
        values[name] = _owner.codec.strict_json_loads(raw)
    receipt = values["supervisor_receipt"]
    _owner.require(type(receipt["os_exit_code"]) is int and receipt["os_exit_code"] == 1
            and receipt["exit_source"] == "held_subprocess_handle_wait"
            and receipt["source_pins_unchanged"] is True, "actual_held_handle_os1_required")
    for reference, digest in receipt["pins"].items():
        path = Path(reference)
        _owner.require(path.is_absolute() and path.is_relative_to(Path(root).resolve().parent), "control_source_escape")
        _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(path.parent, path.name)) == digest, "control_source_changed")
    expected = {"schema_version": _owner.SCHEMA + ".root-terminal-observation", "source_commit": _owner.PRIOR_COMMIT,
                "controls": _owner.deepcopy(_owner.ROOT_CONTROL_PINS), "os_exit_code": 1,
                "exit_source": "held_subprocess_handle_wait", "released": 0,
                "root_manifest_digest": _owner.ROOT_MANIFEST_DIGEST}
    if observation is not None:
        _owner.require(_owner.same(observation, expected), "root_observation_must_match_literal_original_controls")
    return expected


def root_terminal_observation(_owner, root):
    """Return a fact only after reading the literal-pinned original OS1 files."""
    return _owner._root_controls(Path(root).resolve())


def graph_observations(_owner, draft):
    """Compare actual unedited declared endpoints, without issuing admission."""
    flows = draft["content"]["definitions"]["flows"]
    endpoint = lambda value: (value["flow_id"], value["node_id"])
    edges = {(endpoint(edge["from"]), endpoint(edge["to"])) for flow in flows for edge in flow["graph"]["edges"]}
    return [{"classification": "unadmitted_original_graph_observation", "entity_id": handoff["id"],
             "flow_id": flow["id"], "from": _owner.deepcopy(handoff["from"]), "to": _owner.deepcopy(handoff["to"]),
             "expected": "handoff corresponds to declared graph edge",
             "rule_source": "_b_route_candidate.check_graph", "formal_business_finding": False}
            for flow in flows for handoff in flow["handoffs"]
            if (endpoint(handoff["from"]), endpoint(handoff["to"])) not in edges]
