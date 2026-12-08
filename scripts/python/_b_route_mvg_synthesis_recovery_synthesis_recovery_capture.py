"""Mvg synthesis recovery synthesis recovery capture."""

from __future__ import annotations


def _capture_synthesis_recovery_record(
    _owner, root, run, home, expected_run_digest, expected_append_digest,
    root_terminal_observation, transition, original_source_root, current_commit,
    prior_source_root, prior_commit,
):
    _owner.require(not _owner.os.path.lexists(home), "recovery_namespace_occupied")
    raw_run = _owner.codec.read_reference_bytes(run, "run.json")
    raw_append = _owner.codec.read_reference_bytes(run, _owner.WORKSPACE + "/capability-append/append-ledger.json")
    _owner.require(_owner.codec.raw_digest(raw_run) == expected_run_digest and _owner.codec.raw_digest(raw_append) == expected_append_digest,
            "expected_snapshot_changed")
    old, append = _owner.codec.strict_json_loads(raw_run), _owner.codec.strict_json_loads(raw_append)
    _owner.retained_shape(old, append)
    _owner.require(not old.get(_owner.REFERENCE), "already_recovered")
    observation = _owner._root_controls(root, root_terminal_observation)
    before = _owner._snapshot(run)
    frozen, drafts, bindings, rejection = _owner._verify_original(root, run, old, append)
    new_transition = transition.build_mvg_synthesis_transition(root, old, original_source_root, current_commit,
                                                             prior_source_root, prior_commit)
    history = {**old.get("b_route_execution_history", {}),
               old["b_route_execution_transition"]["transition_digest"]: _owner.deepcopy(old["b_route_execution_transition"])}
    _owner.require(_owner._snapshot(run) == before and _owner.codec.read_reference_bytes(run, "run.json") == raw_run
            and _owner.codec.read_reference_bytes(run, _owner.WORKSPACE + "/capability-append/append-ledger.json") == raw_append,
            "original_changed_during_verification")
    _owner._root_controls(root, observation)
    record = {"schema_version": _owner.SCHEMA, "run_id": "m4", "run_ref": _owner.RUN_REF,
              "previous_run": _owner.image(raw_run), "previous_append": _owner.image(raw_append),
              "mutable_preimages": {name: _owner.image(_owner.codec.read_reference_bytes(run, name))
                  for name in ("model-execution.json", "candidates/candidate-2/lineage-execution.json")
                  if name in before["files"]},
              "immutable": _owner._immutable_snapshot(before), "transition": new_transition, "history": history,
              "root_terminal_observation": observation, "prior_commit": _owner.PRIOR_COMMIT,
              "batch_draft_ref": _owner.WORKSPACE + "/capability-append/c1/canonical-draft.json",
              "batch_draft_digest": _owner.codec.canonical_digest(drafts[0]),
              "batch_binding_digest": _owner.codec.canonical_digest(bindings[0]),
              "rejected_synthesis_draft_ref": _owner.WORKSPACE + "/capability-append/c2/canonical-draft.json",
              "rejected_synthesis_draft_digest": _owner.codec.canonical_digest(drafts[1]),
              "rejected_synthesis_binding_digest": _owner.codec.canonical_digest(bindings[1]),
              "schema_rejection": rejection,
              "retained_global_calls": 7, "retained_local_calls": 2, "next_global_call": 8,
              "next_local_call": 3, "maximum_new_synthesis_attempts": 1, "released": 0}
    return old, append, before, observation, raw_run, raw_append, record
