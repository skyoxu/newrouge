"""Locked preparation of the retained partial generation recovery."""

from __future__ import annotations


def prepare_locked(
    _owner, root, run_dir, original_source_root, current_commit, prior_source_root, prior_commit,
    runtime, transition,
):
    raw_run = _owner.codec.read_reference_bytes(run_dir, "run.json")
    raw_append = _owner.codec.read_reference_bytes(run_dir, _owner.WORKSPACE + "/capability-append/append-ledger.json")
    old, append = _owner.codec.strict_json_loads(raw_run), _owner.codec.strict_json_loads(raw_append)
    _owner.retained_shape(old, append)
    _owner.require(not old.get(_owner.REFERENCE) and prior_commit == _owner.PRIOR_COMMIT
            and old["b_route_execution_transition"]["current_commit"] == prior_commit
            and _owner.Path(old["b_route_execution_transition"]["current_source_root"]).resolve() == _owner.Path(prior_source_root).resolve(),
            "already_prepared_or_prior_source_changed")
    new_transition = transition.build_successor_transition(root, old, original_source_root, current_commit,
                                                           prior_source_root, prior_commit)
    history = _owner.deepcopy(old["b_route_execution_history"])
    history[old["b_route_execution_transition"]["transition_digest"]] = _owner.deepcopy(old["b_route_execution_transition"])
    next_state = _owner.deepcopy(old)
    next_state.update(b_route_execution_transition=new_transition, b_route_execution_history=history,
                      b_route_output_schema_policy=runtime.PROVIDER_SCHEMA_POLICY,
                      b_route_input_compact_policy=_owner.compact.CURRENT_SCHEMA)
    binding_ref = _owner.WORKSPACE + "/capability-append/c4/execution-binding-4-r.json"
    draft_ref = _owner.WORKSPACE + "/capability-append/c4/canonical-draft.json"
    binding, draft = _owner.read(run_dir, binding_ref), _owner.read(run_dir, draft_ref)
    _owner.require(_owner.same(runtime.verify_reserved_call(run_dir, old["capability_selection"]["calls"][7]), binding), "batch8_reservation_unproven")
    _owner.require(_owner.same(runtime.decode_generation_carrier(runtime.verify_call(binding)), draft), "batch8_output_unproven")
    frozen = transition.load_prepared(root, next_state)
    materials = runtime.bound_materials(binding, next_state, frozen)
    current = append["current"]
    accepted = runtime.seed(next_state, run_dir / "analysis-input")
    expected = _owner.codec.strict_json_loads(runtime.request_attempt(frozen, batch=1, drafts=[], delivery=runtime.wire_delivery(next_state))["payload"])
    _owner.require(materials["phase"] == "generation" and materials["slot"] == "candidate-2"
            and materials["generation"] == materials["execution"] == materials["lineage_context"] == 1
            and _owner.same(materials["root_request"], expected)
            and _owner.same(materials["prior_candidate"], current["proposal"]) and _owner.same(materials["repair_issue"], current["issue"])
            and _owner.same(materials["accepted_seed"], accepted)
            and materials["lineage_identity"] == runtime.lineage_identity(next_state, accepted, "candidate-2", 1, 1, 1),
            "batch8_partial_request_unproven")
    runtime.planning.validate_draft_chain(frozen, [draft])
    failed = _owner.sources.checked_path(run_dir, _owner.WORKSPACE + "/capability-append/c5")
    failed_preparation = _owner._files(failed)
    _owner.require(bool(failed_preparation["files"]) and not any("execution-binding" in name or name.endswith("r.json")
                                                        for name in failed_preparation["files"]), "c5_must_be_unreserved")
    home = run_dir / "recovery" / _owner.NAMESPACE
    mutable = {"run.json", "model-execution.json", "capability-coordinator.lock",
               "candidates/candidate-2/lineage-execution.json", _owner.WORKSPACE + "/capability-append/append-ledger.json"}
    immutable = _owner._immutable(run_dir, mutable)
    record = {"schema_version": _owner.SCHEMA, "run_id": "c4", "run_ref": run_dir.relative_to(root).as_posix(),
              "previous_run": _owner.image(raw_run), "previous_append": _owner.image(raw_append), "immutable_files": immutable,
              "failed_preparation": failed_preparation, "transition": new_transition, "history": history,
              "output_schema_policy": runtime.PROVIDER_SCHEMA_POLICY, "input_compact_policy": _owner.compact.CURRENT_SCHEMA,
              "original_current": _owner.deepcopy(current),
              "original_local_calls": _owner.deepcopy(append["calls"]), "completed_binding_ref": binding_ref,
              "completed_draft_ref": draft_ref, "completed_binding_digest": _owner.canonical_sha(binding),
              "completed_draft_digest": _owner.canonical_sha(draft), "retained_slots": 8, "released": 0,
              "maximum_prefix_resumes": 1, "candidate_model_used": _owner.model_used(old),
              "candidate_model_remaining": 3900 - _owner.model_used(old), "global_active_elapsed_seconds": old["active_elapsed_seconds"],
              "prior_source_root": str(_owner.Path(prior_source_root).resolve()), "prior_commit": prior_commit}
    record_raw = (_owner.json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    home.mkdir(parents=True, exist_ok=False)
    _owner._durable(home / "claim.json", {"schema_version": _owner.SCHEMA, "record_digest": _owner.codec.raw_digest(record_raw),
                                  "retained_slots": 8}, exclusive=True)
    _owner._durable(home / "record.json", record, exclusive=True)
    reference = {"schema_version": _owner.SCHEMA, "record_ref": (home / "record.json").relative_to(root).as_posix(),
                 "record_digest": _owner.codec.raw_digest(record_raw), "artifact_root": str(root)}
    next_state[_owner.REFERENCE] = reference
    next_state["capability_selection"]["terminal"] = False
    next_state["capability_selection"]["current"]["admissions"]["candidate-2"]["retryable"] = True
    next_state.update(phase="partial-repair-recovery-prepared", selection_status="pending")
    next_state.pop("selection_block_reason", None)
    next_append = _owner.deepcopy(append)
    next_append.setdefault("input_preparation_errors", []).append({"errors": _owner.deepcopy(append["errors"]), "recovery": reference})
    next_append.update(status="generating", errors=[])
    _owner._durable(run_dir / _owner.WORKSPACE / "capability-append/append-ledger.json", next_append)
    _owner._durable(run_dir / "run.json", next_state)
    _owner._durable(home / "committed.json", {"record_digest": reference["record_digest"],
                                       "transition_digest": new_transition["transition_digest"]}, exclusive=True)
    _owner.validate_recovery(root, next_state)
    return {"status": "partial-repair-recovery-prepared", "record": reference, "model_calls": 0,
            "retained_logical_calls": 8, "next_native_dispatch": 9, "next_local_dispatch": 5, "released": 0}
