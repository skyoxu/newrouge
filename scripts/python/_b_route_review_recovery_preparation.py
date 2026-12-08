"""Locked verification and publication of the known review retry."""

from __future__ import annotations


def _read_failed_review(_owner, run_dir, runtime):
    original = _owner.codec.strict_json_loads((run_dir / "run.json").read_bytes())
    _owner.require(not original.get("b_route_review_recovery") and not original.get("b_route_execution_transition"), "already_transitioned")
    desc = runtime.descriptor(original)
    _owner.require(desc["planner"] == "capabilities" and original.get("phase") == "selection-blocked"
            and original.get("selection_block_reason") == "selection_blocked_insufficient_admitted_candidates", "not_supported_terminal")
    ledger = original["capability_selection"]
    calls = ledger["calls"]
    _owner.require(ledger.get("terminal") is True and not ledger["selected"] and len(calls) == 3
            and ledger["total_invocations"] == 3
            and ledger["lineage_invocations"] == {"candidate-1": 3, "candidate-2": 0},
            "not_first_completed_review_failure")
    _owner.require([row["phase"] for row in calls] == ["generate", "generate", "semantic"]
            and all(row.get("candidate") == "candidate-1" and row.get("outcome", {}).get("status") == "completed" for row in calls),
            "unknown_or_wrong_stage")
    current = ledger["current"]
    _owner.require(current["order_index"] == 0 and current.get("execution", 1) == 1
            and set(current["admissions"]) == {"candidate-1"}, "scope_or_execution_changed")
    workspace = _owner.sources.checked_path(run_dir, current["admissions"]["candidate-1"]["workspace"])
    append_path = workspace / "capability-append/append-ledger.json"
    append = _owner.codec.strict_json_loads(append_path.read_bytes())
    _owner.require(append["status"] == "blocked" and not append["records"] and not append["completed"]
            and append["total_invocations"] == 3 and len(append["errors"]) == 1
            and append["errors"][0]["code"] == "append_execution_failure"
            and append["errors"][0]["stage"] == "semantic"
            and "b_route_independent_review_source_support_invalid" in append["errors"][0]["detail"], "wrong_failure_class")
    return original, append, append_path, calls

def _build_review_retry(
    _owner, root, run_dir, original, calls, original_source_root, current_commit, runtime,
    build_transition, load_prepared,
):
    state = _owner.deepcopy(original)
    state["b_route_execution_transition"] = build_transition(root, state, original_source_root, current_commit)
    state["schema_version"] = runtime.CONTINUATION_RUN
    state["b_route_campaign_funding"] = {"schema_version": "newrouge.story25-native-funding.v1",
        "paid_or_unknown_before_run": 55, "campaign_limit": 290,
        "subsequent_full_reservation": 192, "maximum_native_charges": 43, "released": 0}
    frozen = load_prepared(root, state)
    bindings = [runtime.verify_reserved_call(run_dir, row) for row in calls]
    drafts = [runtime.decode_generation_carrier(runtime.verify_call(binding)) for binding in bindings[:2]]
    runtime.planning.validate_draft_chain(frozen, drafts)
    base = runtime.seed(state, run_dir / "analysis-input")
    proposal = {"schema_version": runtime.candidate.SCHEMA, "input_stage": "3b", "input_identity": frozen["input_identity"],
        "provenance": {"kind": "model_draft", "declaration": "Complete original model draft chain; execution separately replayed",
            "upstream_model_history": "declared_model", "draft_chain": drafts, "final_draft_identity": _owner.codec.canonical_digest(drafts[-1])},
        "content": _owner.deepcopy(drafts[-1]["content"])}
    _owner.require(not runtime.machine(root, state, proposal), "generation_not_machine_valid")
    review = runtime.verify_call(bindings[2])
    legacy_materials = runtime.wire.read_prompt(_owner.Path(bindings[2]["prompt_path"]).read_text(encoding="utf-8"), runtime.wire_delivery(state))
    _owner.require(runtime.same_json(legacy_materials["proposal"], proposal) and review["verdict"] == "approved"
            and review["findings"] == [] and all(row["verdict"] == "approved" for row in review["checks"]), "business_failure_or_changed_draft")
    try:
        runtime.review_issues(state, proposal, frozen, review)
    except ValueError as exc:
        _owner.require(str(exc) == "b_route_independent_review_source_support_invalid", "not_only_source_format_failure")
    else:
        raise ValueError("b_route_review_recovery:original_review_was_valid")
    # Prove old generation materials with the original source implementation,
    # separately from the new execution identity; no historical re-signing.
    from _b_route_execution_transition import verify_historical_generation
    historical_check = verify_historical_generation(root, original, bindings[:2], proposal, original_source_root)
    delta = {"candidate": proposal, "generation_calls": bindings[:2], "lineage": {
        "context": 1, "identity": runtime.lineage_identity(state, base, "candidate-1", 1),
        "slot": "candidate-1", "generation": 1, "execution": 1}}
    return state, bindings, proposal, historical_check, delta

def _publish_review_retry(
    _owner, root, run_dir, state, original, append, append_path, bindings, proposal, historical_check, delta,
):
    home = run_dir / "recovery/review-1"
    home.mkdir(parents=True, exist_ok=False)
    # Exclusive claim precedes all mutable native state. A partial transaction
    # has no committed marker and cannot dispatch or be silently retried.
    with (home / "claim.json").open("x", encoding="utf-8") as stream:
        _owner.json.dump({"schema_version": _owner.SCHEMA, "run_id": state["run_id"], "pid": _owner.os.getpid()}, stream)
        stream.flush()
        _owner.os.fsync(stream.fileno())
    mutable = {"run.json", "model-execution.json", "candidates/candidate-1/lineage-execution.json",
               append_path.relative_to(run_dir).as_posix()}
    original_files = {}
    for path in run_dir.rglob("*"):
        if (path.is_file() and not path.is_relative_to(home)
                and path.relative_to(run_dir).as_posix() not in mutable | {"capability-coordinator.lock"}):
            relative = path.relative_to(run_dir).as_posix()
            original_files[relative] = _owner.codec.raw_digest(_owner.sources.checked_path(run_dir, relative).read_bytes())
    record = {"schema_version": _owner.SCHEMA, "run_id": state["run_id"], "run_ref": run_dir.relative_to(root).as_posix(),
        "original_run": original, "original_append": append, "immutable_original_files": original_files,
        "original_control_bytes": {name: {"raw_digest": _owner.codec.raw_digest((run_dir/name).read_bytes()),
            "bytes_base64": _owner.base64.b64encode((run_dir/name).read_bytes()).decode("ascii")} for name in sorted(mutable)},
        "historical_generation_bindings": [_owner.canonical_sha(row) for row in bindings[:2]],
        "historical_generation_verification": historical_check,
        "retained_failed_review_binding": _owner.canonical_sha(bindings[2]), "proposal_sha256": _owner.canonical_sha(proposal),
        "new_dispatch_ordinal": 4, "transition": state["b_route_execution_transition"]}
    record["campaign_funding"] = _owner.deepcopy(state["b_route_campaign_funding"])
    _owner.atomic_json(home / "record.json", record)
    reference = {"schema_version": _owner.SCHEMA, "record_ref": (home / "record.json").relative_to(root).as_posix(),
        "record_digest": _owner.codec.raw_digest((home / "record.json").read_bytes()), "artifact_root": str(root)}
    state["b_route_review_recovery"] = reference
    resumed_append = _owner.deepcopy(append)
    execution_issue = {"code": "append_semantic_execution_invalid", "path": "model", "error_type": "runner_execution_failed",
                       "detail": "Completed original review failed canonical per-obligation source support; explicit recovery review-1"}
    resumed_append.setdefault("execution_errors", []).append({"stage": "semantic", "invocations": 3,
        "original_errors": _owner.deepcopy(append["errors"]), "recovery": reference})
    resumed_append.update(status="generating", errors=[])
    resumed_append["current"].update(proposal=proposal, delta=delta, issue=execution_issue, issues=[execution_issue])
    state["capability_selection"]["terminal"] = False
    state["capability_selection"]["current"]["admissions"]["candidate-1"]["retryable"] = True
    state.update(phase="review-recovery-prepared", selection_status="pending")
    state.pop("selection_block_reason", None)
    _owner.atomic_json(append_path, resumed_append)
    _owner.atomic_json(run_dir / "run.json", state)
    _owner.atomic_json(home / "committed.json", {"record_digest": reference["record_digest"],
        "transition_digest": state["b_route_execution_transition"]["transition_digest"]})
    _owner.validate_recovery(root, state)
    return {"status": "review-recovery-prepared", "record": reference, "model_calls": 0,
            "retained_logical_calls": 3, "next_dispatch": state["run_id"] + ":dispatch:4"}

def prepare_locked(
    _owner, root, run_dir, original_source_root, current_commit, runtime, build_transition, load_prepared,
):
    original, append, append_path, calls = _read_failed_review(_owner, run_dir, runtime)
    state, bindings, proposal, historical_check, delta = _build_review_retry(
        _owner, root, run_dir, original, calls, original_source_root, current_commit, runtime,
        build_transition, load_prepared,
    )
    return _publish_review_retry(
        _owner, root, run_dir, state, original, append, append_path, bindings, proposal, historical_check, delta,
    )
