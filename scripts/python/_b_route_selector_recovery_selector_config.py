"""Selector recovery selector config."""

from __future__ import annotations

from pathlib import Path


def selector_workspace(_owner, root, state, index, attempt):
    _owner.require(_owner.is_selector_recovery(state) and _owner._integer(index, 0) and _owner._integer(attempt, 1), "single_selector_workspace")
    return _owner.sources.checked_path(Path(root).resolve(), _owner.RUN_REF) / "s1/attempt-1"


def selector_transport_policy(_owner, root, state):
    _owner.require(_owner.is_selector_recovery(state), "selector_policy_requires_reference")
    record = _owner.validate_recovery(root, state)
    _owner.require(record["selector_transport_policy"] == _owner._POLICY, "selector_policy_changed")
    return _owner._POLICY


def _record(_owner, root, state):
    reference = state.get(_owner.REFERENCE)
    _owner.require(type(reference) is dict and set(reference) == {"schema_version", "record_ref", "record_digest", "artifact_root"}
            and reference["schema_version"] == _owner.SCHEMA and reference["record_ref"] == _owner.RUN_REF + "/recovery/s1/record.json"
            and Path(reference["artifact_root"]).resolve() == root, "closed_reference")
    raw = _owner.codec.read_reference_bytes(root, reference["record_ref"])
    _owner.require(_owner.codec.raw_digest(raw) == reference["record_digest"], "record_digest_changed")
    record = _owner.codec.strict_json_loads(raw)
    fields = {"schema_version", "run_id", "run_ref", "anchor_identity", "previous_run", "model_execution_preimage",
              "transition", "history", "selector_transport_policy", "retained_calls", "maximum_selector_dispatches", "released"}
    _owner.require(set(record) == fields and record["schema_version"] == _owner.SCHEMA and record["run_id"] == "m4"
            and record["run_ref"] == _owner.RUN_REF and _owner._integer(record["retained_calls"], 12)
            and _owner._integer(record["maximum_selector_dispatches"], 1) and _owner._integer(record["released"], 0)
            and record["selector_transport_policy"] == _owner._POLICY, "closed_record")
    _owner.require(record["previous_run"]["raw_digest"] == _owner.ORIGINAL_RUN_DIGEST, "original_raw_preimage_changed")
    path = _owner.sources.checked_path(root, reference["record_ref"]).parent
    _owner.require(_owner.same(_owner.read(path, "claim.json"), {"schema_version": _owner.SCHEMA, "record_digest": reference["record_digest"],
                                          "retained_calls": 12, "maximum_selector_dispatches": 1}), "prepare_claim_changed")
    marker = _owner.read(path, "committed.json")
    _owner.require(set(marker) == {"record_digest", "transition_digest", "prepared_run_digest"}
            and marker["record_digest"] == reference["record_digest"]
            and marker["transition_digest"] == record["transition"]["transition_digest"], "partial_preparation")
    initial = _owner._prepared_state(_owner.codec.strict_json_loads(_owner.image_bytes(record["previous_run"])), record, reference)
    initial_raw = (_owner.json.dumps(initial, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    _owner.require(marker["prepared_run_digest"] == _owner.codec.raw_digest(initial_raw), "prepared_target_digest_changed")
    return record


def validate_recovery(_owner, root, state):
    root = Path(root).resolve()
    _owner.require(_owner.is_selector_recovery(state), "selector_reference_required")
    record = _owner._record(root, state)
    capture = _owner.capture_retained_selector(root)
    _owner.require(_owner.same(record["anchor_identity"], capture["anchor_identity"])
            and _owner.same(state["b_route_execution_transition"], record["transition"])
            and _owner.same(state["b_route_execution_history"], record["history"]), "source_frame_changed")
    original = _owner.verify_retained_selector_capture(root, capture, current_state=state)
    _owner.require(_owner.same(_owner.codec.strict_json_loads(_owner.image_bytes(record["previous_run"])), original), "archived_r19_frame_changed")
    model_ref = _owner.RUN_REF + "/model-execution.json"
    _owner.require(record["model_execution_preimage"]["raw_digest"] == capture._anchor["manifest"]["files"][model_ref],
            "original_model_projection_changed")
    _owner.image_bytes(record["model_execution_preimage"])
    import _b_route_mvg_synthesis_recovery as previous
    previous.validate_recovery(root, original)  # Genuine R19 frame, never new epoch masquerading as old.
    if len(state["capability_selection"]["calls"]) == 13:
        intent_path = _owner.sources.checked_path(root, state[_owner.REFERENCE]["record_ref"]).with_name("intent.json")
        expected_intent = {"schema_version": _owner.SCHEMA + ".selector-intent", "record_digest": state[_owner.REFERENCE]["record_digest"],
                           "anchor_identity": record["anchor_identity"], "retained_calls": 12,
                           "request_identity": state["capability_selection"]["calls"][12]["request_identity"], "next_global_call": 13}
        _owner.require(_owner.same(_owner.read(intent_path.parent, intent_path.name), expected_intent), "selector_intent_changed_or_missing")
    return record
