"""Selector recovery selector admission."""

from __future__ import annotations

from pathlib import Path


def prepare(
    _owner, root, run_dir, *, prior_source_root, prior_commit, original_source_root,
    current_commit, retained_capture,
):
    import _b_route_execution_transition as transition
    from _mvg_capability_checkpoint import coordinator_lock
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    _owner.require(run == _owner.sources.checked_path(root, _owner.RUN_REF) and prior_commit == _owner.PRIOR_COMMIT, "explicit_original_selector_run")
    _owner.path_preflight(root)
    home = run / "recovery/s1"
    with coordinator_lock(run), transition._verification_transaction():
        _owner.require(not _owner.os.path.lexists(home) and not _owner.os.path.lexists(run / "s1"), "selector_namespace_occupied")
        original = _owner.verify_retained_selector_capture(root, retained_capture,
            current_state=_owner.read(root, _owner.RUN_REF + "/run.json"))
        raw_run = _owner.codec.read_reference_bytes(run, "run.json")
        raw_model = _owner.codec.read_reference_bytes(run, "model-execution.json")
        next_epoch = transition.build_mvg_selector_transition(root, original, original_source_root,
            current_commit, prior_source_root, prior_commit, retained_capture=retained_capture)
        history = {**original.get("b_route_execution_history", {}),
                   original["b_route_execution_transition"]["transition_digest"]: original["b_route_execution_transition"]}
        record = {"schema_version": _owner.SCHEMA, "run_id": "m4", "run_ref": _owner.RUN_REF,
                  "anchor_identity": retained_capture["anchor_identity"], "previous_run": _owner.image(raw_run),
                  "model_execution_preimage": _owner.image(raw_model), "transition": next_epoch, "history": history,
                  "selector_transport_policy": _owner._POLICY, "retained_calls": 12, "maximum_selector_dispatches": 1, "released": 0}
    with coordinator_lock(run):
        _owner.verify_retained_selector_capture(root, retained_capture, current_state=_owner.read(root, _owner.RUN_REF + "/run.json"))
        _owner.require(not _owner.os.path.lexists(home) and not _owner.os.path.lexists(run / "s1")
                and _owner.codec.read_reference_bytes(run, "run.json") == raw_run
                and _owner.codec.read_reference_bytes(run, "model-execution.json") == raw_model, "prepare_raw_cas_changed")
        home.mkdir(parents=True, exist_ok=False)
        raw_record = _owner._json_bytes(record)
        digest = _owner.codec.raw_digest(raw_record)
        reference = {"schema_version": _owner.SCHEMA, "record_ref": _owner.RUN_REF + "/recovery/s1/record.json",
                     "record_digest": digest, "artifact_root": str(root)}
        value = _owner._prepared_state(original, record, reference)
        _owner._start_transaction(root, "prepare", record, raw_run, _owner._json_bytes(value))
    transition.validate_transition(root, value)
    _owner.validate_recovery(root, value)
    return {"status": "selector-recovery-prepared", "record": reference, "retained_calls": 12,
            "next_dispatch": "m4:dispatch:13", "model_calls": 0, "released": 0}


def path_preflight(_owner, root):
    """Conservative path arithmetic only; no filesystem or registry change."""
    run = Path(root).resolve() / _owner.RUN_REF
    suffix = "." + "9" * 10 + "." + "9" * 20 + "." + "f" * 32 + ".tmp"
    paths = [run / "s1/attempt-1/llm-sandbox/attempt-1/selection/runner-input-integrity.json",
             run / "s1/attempt-1/execution-binding-1-selection.json", run / "recovery/s1/intent.json"]
    lengths = {str(path): len(str(path) + suffix) for path in paths}
    _owner.require(max(lengths.values()) <= 259, "legacy_atomic_path_over_259")
    return {"limit": 259, "maximum_atomic_path_chars": max(lengths.values()), "paths": lengths}


def authorize_selector_reservation(_owner, root, state, *, phase, candidate, request_identity, reservation):
    """One intent after actual final preflight; original reserve owns row13."""
    _owner.require(_owner.is_selector_recovery(state) and phase == "selection" and candidate is None, "selector_only_no_regeneration")
    record = _owner.validate_recovery(root, state)
    _owner.require(_owner.same(_owner.read(root, _owner.RUN_REF + "/run.json"), state), "actual_coordinator_state_changed")
    _owner.require(_owner._integer(state["capability_selection"]["total_invocations"], 12), "selector_intent_already_reserved")
    request = request_identity
    workspace = _owner.selector_workspace(root, state, 0, 1) / "llm-sandbox/attempt-1/selection"
    _owner.require(_owner._integer(request["attempt"], 1) and request["workspace"] == workspace.relative_to(Path(root) / _owner.RUN_REF).as_posix()
            and request.get("selector_transport_policy") == _owner._POLICY
            and request["selection_input_sha256"] == state["capability_selection"]["current"]["input_sha256"],
            "exact_selector_request_required")
    path = _owner.sources.checked_path(root, state[_owner.REFERENCE]["record_ref"]).with_name("intent.json")
    _owner.require(type(reservation) is dict and _owner.same(reservation.get("request_identity"), request), "parent_reservation_required")
    _owner.require(not _owner.os.path.lexists(path), "selector_intent_occupied_reconcile_required")
    before = _owner.codec.read_reference_bytes(root, _owner.RUN_REF + "/run.json")
    after = _owner.deepcopy(state)
    after["capability_selection"]["total_invocations"] = 13
    after["capability_selection"]["calls"].append(_owner.deepcopy(reservation))
    # Parent constructs the exact paid row. The journal closes intent -> that
    # row before reserve returns; interruption is reconciled with zero dispatch.
    _owner._start_transaction(root, "reservation", record, before, _owner._json_bytes(after), row=reservation)
