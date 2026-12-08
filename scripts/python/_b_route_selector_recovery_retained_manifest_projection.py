"""Selector recovery retained manifest projection."""

from __future__ import annotations

from pathlib import Path


def _current_projection(_owner, anchor, state):
    original = anchor["original_state"]
    ledger, before = state["capability_selection"], original["capability_selection"]
    calls = ledger["calls"]
    _owner.require(_owner._integer(ledger["total_invocations"], len(calls)) and 12 <= len(calls) <= 13
            and _owner.same(calls[:12], before["calls"]) and _owner.same(ledger["lineage_invocations"], before["lineage_invocations"]),
            "paid_prefix_or_lineage_changed")
    _owner.require(_owner._integer(ledger.get("generation", 1), 1), "generation_changed")
    for key in ("binding", "order", "replacement_events", "replacement_depths", "replacement_round", "reopen_history"):
        _owner.require(_owner.same(ledger.get(key), before.get(key)), "selector_cannot_change_candidate_history:" + key)
    for key in ("run_id", "runtime_identity", "planning_runtime", "input_stage", "analysis_identity_sha256",
                "mvg.run_invocation_limit", "mvg.run_invocation_limit_source", "b_route_campaign_funding",
                "runner_configuration", "recovery", "b_route_mvg_synthesis_recovery", "b_route_output_schema_policy",
                "b_route_input_compact_policy", "checkpoint_strategy", "checkpoint_schema_version"):
        _owner.require(_owner.same(state.get(key), original.get(key)), "retained_identity_changed:" + key)
    _owner.require(_owner._number(state["active_elapsed_seconds"])
            and state["active_elapsed_seconds"] >= original["active_elapsed_seconds"], "clock_refunded")
    view = _owner._original_admissions(state)
    _owner.require(_owner._integer(view.get("execution", 1), 1), "execution_changed")
    for key in ("admissions", "aliases", "input_identity", "input_sha256"):
        _owner.require(_owner.same(view[key], before["current"][key]), "admitted_selector_input_changed:" + key)
    if len(calls) == 13:
        row = calls[12]
        _owner.require(_owner._integer(row["number"], 13) and row["reservation_id"] == "m4:dispatch:13"
                and row["phase"] == "selection" and row.get("candidate") is None
                and _owner._integer(row["generation"], 1) and _owner._integer(row["execution"], 1)
                and _owner._integer(row["request_identity"]["attempt"], 1)
                and row["request_identity"].get("selector_transport_policy") == _owner._POLICY
                and row["request_identity"].get("selection_input_sha256") == anchor["selection"]["input_sha256"],
                "only_one_original_selector_dispatch")
    return view


def _close_sources(_owner, root, anchor):
    _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(root.parent, "continue_story25_mvg_synthesis_recovery_v17.py")) ==
            anchor["source"]["verifier_bridge_sha256"], "original_verifier_bridge_changed")
    source_hashes = anchor["source"]["source_hashes"]
    for reference, value in source_hashes["sources"].items():
        source = Path(reference)
        _owner.require(source.is_absolute() and source.is_relative_to(root.parent), "original_source_escape")
        for name, expected in value["manifest"].items():
            _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(source, name)) == expected["raw_digest"],
                    "original_source_changed:" + name)
    home = root / "logs/ci/v17"
    for name, digest in anchor["terminal_controls"].items():
        _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(home, name)) == digest, "original_terminal_control_changed")
