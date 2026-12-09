"""Proof for progress recorded by the partial generation owner."""

from __future__ import annotations


def _replacement_authorized(_owner, owner, local, current, original):
    context = current.get("context")
    if (type(context) is not int or context <= 1 or current.get("proposal") is not None
            or current.get("issue") is not None or current.get("delta") is not None
            or current.get("issue_attempts") != {} or current.get("capability_id") != original["capability_id"]):
        return False
    ledger = owner["capability_selection"]
    events = ledger.get("replacement_events", [])
    for event in events:
        if (event.get("candidate") != "candidate-2" or event.get("context") != context
                or event.get("scope_id") != original["capability_id"] or type(event.get("round")) is not int
                or not 1 <= event["round"] <= 3 or type(event.get("event_number")) is not int
                or not 1 <= event["event_number"] <= len(events) or not _owner.same(events[event["event_number"] - 1], event)
                or ledger.get("replacement_depths", {}).get("candidate-2") != event["round"]):
            continue
        if (sum(_owner.same(row, event) for row in local.get("replacement_reservations", [])) == 1
                and any(row.get("capability_id") == original["capability_id"] and row.get("context") == context - 1
                        and row.get("issue_id") == event.get("issue_id") and row.get("repair_attempts") == 3
                        for row in local.get("restarts", []))):
            return True
    return False

def _retained_machine_rejection(_owner, root, runtime, owner, local, current, record, row, materials, proposal):
    original = record["original_current"]
    if (not _owner.same(current.get("proposal"), original["proposal"]) or not _owner.same(current.get("delta"), original["delta"])
            or not _owner.same(current.get("issue"), original["issue"])
            or not _owner.same(materials.get("prior_candidate"), current["proposal"])
            or not _owner.same(materials.get("repair_issue"), current["issue"])):
        return False
    entries = [entry for entry in local.get("rejected_repairs", [])
               if entry.get("capability_id") == current["capability_id"]
               and entry.get("context") == current["context"]
               and entry.get("invocations") == row["request_identity"]["attempt"]
               and "repair_new_machine_issue" in entry.get("errors", [])]
    if len(entries) != 1:
        return False
    before = runtime.preservation(local["accepted"], current["proposal"]) + runtime.machine(root, owner, current["proposal"])
    after = runtime.preservation(local["accepted"], proposal) + runtime.machine(root, owner, proposal)
    return bool({_owner.issue_key(item) for item in after} - {_owner.issue_key(item) for item in before})

def _known_successor(_owner, root, state, record, owner, current):
    """Authenticate later progress from the owner, never a stale worker copy."""
    later = owner["capability_selection"]["calls"][8:]
    if not later or any(row.get("outcome", {}).get("status") != "completed" for row in later):
        return False
    _owner._claimed(root, state, record)
    run = _owner.sources.checked_path(root, record["run_ref"])
    local = _owner.read(run, _owner.WORKSPACE + "/capability-append/append-ledger.json")
    if not _owner.same(local.get("current"), current):
        return False
    previous_append = _owner.codec.strict_json_loads(_owner.image_bytes(record["previous_append"]))
    _owner.require(_owner.same(local["accepted"], previous_append["accepted"]), "successor_accepted_seed_changed")
    frozen = _owner.read(run, "analysis-input/b-route-prepared.json")
    _owner.require(_owner.canonical_sha(frozen) == owner["planning_runtime"]["frozen_sha256"]
            and frozen["input_identity"] == owner["planning_runtime"]["input_identity"], "successor_frozen_changed")
    import _b_route_planning_runtime as runtime
    replacement = _owner._replacement_authorized(owner, local, current, record["original_current"])
    for row in reversed(later):
        if (row.get("candidate") != "candidate-2" or row.get("phase") not in {"generate", "repair"}
                or row.get("request_identity", {}).get("synthesis") is not True):
            continue
        binding = runtime.verify_reserved_call(run, row)
        _owner.require(type(binding) is dict, "successor_binding_missing")
        materials = runtime.bound_materials(binding, owner, frozen)
        draft = runtime.decode_generation_output(frozen, materials, runtime.verify_call(binding))
        drafts = [item["value"] for item in materials["root_request"]["input"]["prior_drafts"]] + [draft]
        expected = {"schema_version": runtime.candidate.SCHEMA, "input_stage": "3b", "input_identity": frozen["input_identity"],
            "provenance": {"kind": "model_draft", "declaration": "Complete original model draft chain; execution separately replayed",
                "upstream_model_history": "declared_model", "draft_chain": drafts, "final_draft_identity": _owner.canonical_sha(draft)},
            "content": _owner.deepcopy(draft["content"])}
        _owner.require(materials["phase"] == "generation" and materials["slot"] == "candidate-2"
                and materials["generation"] == row["generation"] == 1
                and materials["execution"] == row["execution"] == 1
                and type(materials["lineage_context"]) is int
                and _owner.same(materials["accepted_seed"], local["accepted"])
                and materials["lineage_identity"] == runtime.lineage_identity(owner, local["accepted"], "candidate-2",
                                                                            materials["lineage_context"], 1, 1),
                "successor_request_or_lineage_changed")
        runtime.planning.validate_draft_chain(frozen, drafts)
        if replacement and materials["lineage_context"] == current["context"] - 1:
            return True
        if materials["lineage_context"] == current["context"] and (_owner.same(current.get("proposal"), expected)
                or _owner._retained_machine_rejection(root, runtime, owner, local, current, record, row, materials, expected)):
            return True
    return False
