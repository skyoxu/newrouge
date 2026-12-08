"""Mvg synthesis recovery synthesis packaging."""

from __future__ import annotations

from pathlib import Path


def call_root(_owner, state, workspace, number, slot):
    _owner.require(type(number) is int and number >= 1, "local_call_number")
    base = Path(workspace) / "capability-append"
    if _owner._active_recovery(state) and slot == "candidate-2" and number >= 3:
        return base / _owner.NAMESPACE / ("c" + str(number))
    return base / ("c" + str(number))


def _resume_marker(_owner, record, state):
    return {"schema_version": _owner.SCHEMA + ".synthesis-claim", "record_digest": state[_owner.REFERENCE]["record_digest"],
            "old_global_calls": 7, "old_local_calls": 2, "next_local_call": 3,
            "batch_draft_digest": record["batch_draft_digest"],
            "rejected_synthesis_draft_digest": record["rejected_synthesis_draft_digest"]}


def _check_synthesis_claim(_owner, root, state, record):
    path = _owner.sources.checked_path(root, state[_owner.REFERENCE]["record_ref"]).with_name("synthesis-claim.json")
    _owner.require(_owner.same(_owner.read(path.parent, path.name), _owner._resume_marker(record, state)), "synthesis_claim_missing_or_changed")


def _retained_generation(_owner, root, state, workspace, frozen, accepted, prior, issue, context, *, consume_claim):
    """One complete verification algorithm shared by preview and actual resume."""
    if not _owner._active_recovery(state) or state.get("runtime_slot") != "candidate-2":
        return None
    root = Path(root).resolve()
    record = _owner.validate_recovery(root, state)
    run = _owner.sources.checked_path(root, _owner.RUN_REF)
    _owner.require(Path(workspace).resolve() == (run / _owner.WORKSPACE).resolve(), "workspace_changed")
    if prior is not None or issue is not None or context != 1:
        _owner._later_native_proposal(root, state, record, prior, issue, context)
        return None
    owner = _owner.read(root, _owner.RUN_REF + "/run.json")
    _owner.require(_owner.same(owner.get(_owner.REFERENCE), state.get(_owner.REFERENCE))
            and owner["capability_selection"]["total_invocations"] == 7
            and _owner.same(owner["capability_selection"]["calls"], state["capability_selection"]["calls"]),
            "synthesis_already_reserved_or_owner_changed")
    local = _owner.read(run, _owner.WORKSPACE + "/capability-append/append-ledger.json")
    old_append = _owner.codec.strict_json_loads(_owner.image_bytes(record["previous_append"]))
    _owner.require(local["total_invocations"] == 2 and _owner.same(local["calls"], old_append["calls"])
            and _owner.same(local["current"], old_append["current"]) and _owner.same(accepted, old_append["accepted"]),
            "initial_proposal_or_counts_changed")
    path = _owner.sources.checked_path(root, state[_owner.REFERENCE]["record_ref"]).with_name("synthesis-claim.json")
    _owner.require(not _owner.os.path.lexists(path), "synthesis_intent_already_consumed")
    import _b_route_planning_runtime as runtime
    drafts, bindings = [], []
    for index, prefix in [(5, "batch"), (6, "rejected_synthesis")]:
        binding = runtime.verify_reserved_call(run, owner["capability_selection"]["calls"][index])
        draft = _owner.read(run, record[prefix + "_draft_ref"])
        _owner.require(_owner.codec.canonical_digest(binding) == record[prefix + "_binding_digest"]
                and _owner.codec.canonical_digest(draft) == record[prefix + "_draft_digest"]
                and _owner.same(runtime.decode_generation_carrier(runtime.verify_call(binding)), draft), "completed_draft_changed")
        material = runtime.bound_materials(binding, state, frozen)
        _owner.require(_owner.same(material["root_request"], _owner.json_request(runtime, frozen, drafts, index == 5, state))
                and _owner.same(material["accepted_seed"], accepted) and material["slot"] == "candidate-2"
                and material["prior_candidate"] is material["repair_issue"] is None
                and material["generation"] == material["execution"] == material["lineage_context"] == context == 1
                and material["lineage_identity"] == runtime.lineage_identity(state, accepted, "candidate-2", 1, 1, 1),
                "completed_draft_request_changed")
        drafts.append(draft)
        bindings.append(binding)
        runtime.planning.validate_draft_chain(frozen, drafts)
    if consume_claim:
        _owner._durable(path, _owner._resume_marker(record, state), exclusive=True)
    return drafts, bindings


def preview_generation(_owner, root, state, workspace, frozen, accepted, prior, issue, context):
    """No claim/write/dispatch; this result is not admission or model evidence."""
    _owner.require(prior is None and issue is None and _owner._integer(context, 1), "preview_only_initial_extra_synthesis")
    return _owner._retained_generation(root, state, workspace, frozen, accepted, prior, issue, context, consume_claim=False)


def resume_generation(_owner, root, state, workspace, frozen, accepted, prior, issue, context):
    """Retain both paid drafts, even rejected content; one new final synthesis."""
    return _owner._retained_generation(root, state, workspace, frozen, accepted, prior, issue, context, consume_claim=True)
