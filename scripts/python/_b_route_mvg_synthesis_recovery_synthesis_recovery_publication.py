"""Mvg synthesis recovery synthesis recovery publication."""

from __future__ import annotations


def _publish_recovery_preimages(_owner, root, run, home, before, observation, record, old, append, raw_run, raw_append):
    _owner.require(not _owner.os.path.lexists(home) and _owner._snapshot(run) == before, "preparation_closing_changed")
    _owner._root_controls(root, observation)
    home.mkdir(parents=True, exist_ok=False)
    import json
    record_raw = (json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    digest = _owner.codec.raw_digest(record_raw)
    _owner._durable(home / "claim.json", {"schema_version": _owner.SCHEMA, "record_digest": digest,
             "retained_global_calls": 7, "retained_local_calls": 2}, exclusive=True)
    _owner._durable(home / "record.json", record, exclusive=True)
    reference = {"schema_version": _owner.SCHEMA, "record_ref": (home / "record.json").relative_to(root).as_posix(),
                 "record_digest": digest, "artifact_root": str(root)}
    next_state = _owner.deepcopy(old)
    next_state.update(b_route_execution_transition=record["transition"], b_route_execution_history=record["history"],
                      phase="mvg-synthesis-recovery-prepared", selection_status="pending")
    next_state[_owner.REFERENCE] = reference
    next_state.pop("selection_block_reason", None)
    next_state["capability_selection"]["terminal"] = False
    next_state["capability_selection"]["current"]["admissions"]["candidate-2"]["retryable"] = True
    next_append = _owner.deepcopy(append)
    next_append.setdefault("execution_errors", []).append({"stage": "generate", "invocations": 2,
                  "original_errors": _owner.deepcopy(append["errors"]), "recovery": reference})
    next_append.update(status="generating", errors=[])
    _owner.require(_owner.codec.read_reference_bytes(run, "run.json") == raw_run
            and _owner.codec.read_reference_bytes(run, _owner.WORKSPACE + "/capability-append/append-ledger.json") == raw_append,
            "raw_cas_changed")
    _owner._durable(run / _owner.WORKSPACE / "capability-append/append-ledger.json", next_append)
    _owner._durable(run / "run.json", next_state)
    _owner._durable(home / "committed.json", {"record_digest": digest,
             "transition_digest": record["transition"]["transition_digest"]}, exclusive=True)
    return reference
