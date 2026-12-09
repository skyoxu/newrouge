"""Recover or execute finalist ranking against frozen candidate evidence."""

from __future__ import annotations

def _recover_ranking(turn, aliases, identity, input_sha):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    scopes, index, prefix = turn.scopes, turn.index, turn.prefix
    accepted, current, root = turn.accepted, turn.current, coordinator.root
    run_dir, state, ledger = coordinator.run_dir, coordinator.state, coordinator.ledger
    is_3b, persist = coordinator.is_3b, coordinator.persist
    selection = None
    selection_root = run_dir / "capability-selection" / f"scope-{index + 1}"
    if m.generation(state) > 1:
        selection_root = run_dir / "capability-selection" / f"generation-{m.generation(state)}" / f"scope-{index + 1}"
    if current.get("execution", 1) > 1:
        selection_root /= f"execution-{current['execution']}"
    attempts = current["selection_attempts"]
    for recorded in attempts:
        if recorded.get("status") == "running":
            # A receipt written before journal publication can be
            # recovered locally. Missing output keeps the reserved
            # attempt consumed; it never earns a free retry slot.
            number = recorded["attempt"]
            if m._selector_recovery_active(state):
                from _b_route_selector_recovery import selector_workspace
                workspace = selector_workspace(root, state, index, number)
            else:
                workspace = selection_root / f"attempt-{number}"
            output = workspace / "llm-sandbox" / f"attempt-{number}" / "selection/selection.json"
            receipt_path = workspace / "selection-receipt.json"
            if receipt_path.is_file():
                result = m.load_json(output, {})
                label = aliases.get(result.get("selected"))
                if label not in m.candidate_labels(state):
                    raise ValueError("capability_selection_recovered_output_invalid")
                proposal, proof, _ = m.candidate_artifacts(root, run_dir, state, scopes, index, accepted,
                                                        prefix, current["admissions"][label])
                recorded.update(status="completed", aliases=m.deepcopy(aliases), admissions=m.deepcopy(current["admissions"]),
                    input_identity=identity, input_sha256=input_sha, selected_candidate=label,
                    record=proof["records"][-1], proposal_sha256=m.canonical_sha(proposal),
                    selection_path=output.relative_to(run_dir).as_posix(), selection_sha256=m.file_sha(output),
                    receipt_path=receipt_path.relative_to(run_dir).as_posix(), receipt_sha256=m.file_sha(receipt_path))
            else:
                recorded.update(status="interrupted", error="selection_receipt_missing")
                if is_3b(state):
                    ledger["terminal"] = True
                    persist()
                    raise ValueError("b_route_selection_completed_evidence_not_published")
        if recorded.get("status") != "completed":
            continue
        m._selected_step(root, run_dir, state, scopes, index, accepted, prefix, recorded)
        selection = recorded
        break
    return selection_root, attempts, selection


def _prepare_ranking(turn, aliases, identity, selection_root, attempts):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    scopes, index, scope = turn.scopes, turn.index, turn.scope
    prefix, accepted, current = turn.prefix, turn.accepted, turn.current
    root, run_dir, state = coordinator.root, coordinator.run_dir, coordinator.state
    is_3b, pm, persist = coordinator.is_3b, coordinator.pm, coordinator.persist
    paused_attempt = next((row for row in attempts if row.get("status") == "paused"), None)
    current["stage"] = "selection-preparing"
    number = paused_attempt["attempt"] if paused_attempt is not None else (len(attempts) + 1)
    if m._selector_recovery_active(state):
        from _b_route_selector_recovery import selector_workspace
        workspace = selector_workspace(root, state, index, number)
    else:
        workspace = selection_root / f"attempt-{number}"
    workspace.mkdir(parents=True, exist_ok=True)
    prepared = workspace / "analysis-input"
    if not prepared.exists():
        m.shutil.copytree(run_dir / "analysis-input", prepared)
    for alias, label in aliases.items():
        proposal, _, _ = m.candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix,
                                            current["admissions"][label])
        m.atomic_json(workspace / f"{alias}.json", proposal)
    from _mvg_capability_generation import complete_scope_context, review_projection
    from _mvg_evidence_transport import model_context, lossless_context
    from _b_route_planning_runtime import wire_delivery
    complete_wire = is_3b(state) and wire_delivery(state) is not None
    comparison = {alias: (lambda value: value if complete_wire else model_context(value))(
        complete_scope_context(prepared, scope, accepted, m.load_json(workspace / f"{alias}.json"))) for alias in aliases}
    if is_3b(state):
        from _b_route_planning_runtime import wire, compact
        selection_work = compact._work(None)
        encoded_comparison = wire.factor_lossless_context(comparison, work=selection_work)
        wire.artifact_text(encoded_comparison, work=selection_work)
    else:
        selection_work = None
        encoded_comparison = lossless_context(comparison)
    m.atomic_json(workspace / "comparison-context.json", encoded_comparison)
    for alias in aliases:
        projected, _ = review_projection(scope, accepted, m.load_json(workspace / f"{alias}.json"))
        m.atomic_json(workspace / f"comparison-{alias}.json", projected)
    m.atomic_json(workspace / "accepted-seed.json", accepted)
    projected_seed, _ = review_projection(scope, accepted, accepted)
    m.atomic_json(workspace / "comparison-seed.json", projected_seed)
    public_identity = {key: value for key, value in identity.items() if key != "candidates"}
    public_identity["candidates"] = {alias: {key: value for key, value in candidate.items()
        if key != "lineage"} for alias, candidate in identity["candidates"].items()}
    prompt = (("Compare only the admitted increments in " + ", ".join(alias + ".json" for alias in aliases) + ". ")
        + "accepted-seed.json is read-only context and is never a candidate or fallback. All candidates share the "
        "same frozen input and base. Do not demand coverage of future Capabilities. Rank source fidelity, "
        "journey coherence, affected handoffs, verification feasibility and cumulative impact. Select one "
        "candidate without mixing. Read comparison-context.json for complete relevant frozen authority "
        "and evidence. Its lossless references are defined in the same file. All candidates passed machine and independent semantic admission; "
        "return only viable reviews, no additional hard veto. Candidate order and labels convey no quality. "
        "Return strict selection JSON with unique consecutive ranks; the winner must rank 1. No tools.\n" +
        pm.json.dumps({"scope": scope, "identity": public_identity}, ensure_ascii=False))
    if complete_wire:
        from _b_route_planning_runtime import selector_materials, selector_prompt
        materials = selector_materials(state, m.load_json(prepared / "b-route-prepared.json"), scope,
            public_identity, accepted, {label: m.load_json(workspace / f"{alias}.json")
                for alias, label in aliases.items()}, aliases, workspace, work=selection_work)
        prompt = selector_prompt(materials, work=selection_work)
    if paused_attempt is not None:
        recorded = paused_attempt
    else:
        recorded = {"attempt": number, "status": "preparing"}
        if is_3b(state):
            recorded.update(generation=m.generation(state), execution=current.get("execution", 1))
    persist()
    return workspace, prompt, complete_wire, number, recorded


def _execute_ranking(turn, aliases, identity, input_sha, attempts, workspace, prompt, complete_wire, number, recorded):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    scopes, index, prefix = turn.scopes, turn.index, turn.prefix
    accepted, current, root = turn.accepted, turn.current, coordinator.root
    run_dir, state, backend = coordinator.run_dir, coordinator.state, coordinator.backend
    selector_factory, ledger, is_3b = coordinator.selector_factory, coordinator.ledger, coordinator.is_3b
    pm, reserve, publish_outcome = coordinator.pm, coordinator.reserve, coordinator.publish_outcome
    slice_exhausted = coordinator.slice_exhausted
    pm._validate_input_freshness(root, run_dir, state)
    from _mvg_capability_generation import preflight_runner_payload
    from _b_route_planning_runtime import enabled, selection_schema
    schema = selection_schema(state) if enabled(state) else pm.mvg_selection_output_schema(incumbent_present=False)
    # Measure the exact runner wrapper with all complete files.
    sandbox = workspace / "llm-sandbox" / f"attempt-{number}" / "selection"
    sandbox.mkdir(parents=True, exist_ok=True)
    if not complete_wire:
        for alias in aliases:
            m.shutil.copyfile(workspace / f"comparison-{alias}.json", sandbox / f"{alias}.json")
        m.shutil.copyfile(workspace / "comparison-seed.json", sandbox / "accepted-seed.json")
        m.shutil.copyfile(workspace / "comparison-context.json", sandbox / "comparison-context.json")
    preflight_runner_payload(workspace, number, prompt, schema, "selection.json")
    future_scopes = len(scopes) - index - 1
    m.selector_cost_preflight(workspace / "stage-cost.json",
        remaining_run=state.get("mvg.run_invocation_limit", 192) - ledger["total_invocations"],
        lineage_invocations=ledger["lineage_invocations"], future_scopes=future_scopes, state=state)
    def dispatch_selection(request_identity=None):
        def publish(reservation):
            recorded.update(status="running", reservation_id=reservation["reservation_id"])
            if all(row is not recorded for row in attempts):
                attempts.append(recorded)
            current["stage"] = "selection-executing"
        return reserve("selection", request_identity=request_identity, publish=publish)
    selected_invoke = (selector_factory(workspace, outcome=publish_outcome) if is_3b(state)
        else selector_factory(workspace))
    if is_3b(state):
        from _b_route_3b_segmented_runtime import is_segmented_state, slice_pause_guard
        if is_segmented_state(state):
            with slice_pause_guard(slice_exhausted):
                output, execution = selected_invoke(prompt, number,
                    output_name="selection.json", output_schema_path=workspace / "output-schema.json",
                    output_schema=schema, before_dispatch=dispatch_selection)
        else:
            output, execution = selected_invoke(prompt, number,
                output_name="selection.json", output_schema_path=workspace / "output-schema.json",
                output_schema=schema, before_dispatch=dispatch_selection)
    else:
        output, execution = selected_invoke(prompt, number,
            output_name="selection.json", output_schema_path=workspace / "output-schema.json",
            output_schema=schema, before_dispatch=dispatch_selection)
    result = m.parse_model_json(output)
    errors = m.selection_errors(state, result, candidate_labels=set(m.candidate_labels(state)),
        incumbent_present=False, alias_mapping=aliases, viable_labels=set(m.candidate_labels(state)))
    if errors:
        raise ValueError("capability_selection_output_invalid:" + str(errors))
    receipt = {"schema_version": "newrouge.mvg-selection-execution-receipt.v1",
        "attempt": number, "backend": backend, "analysis_identity_sha256": state["analysis_identity_sha256"],
        "selection_input_sha256": input_sha, "output_sha256": m.file_sha(output),
        "runner_info": execution["backend_info"], "runner_receipt": execution["receipt"], "returncode": 0}
    if is_3b(state):
        receipt["execution_binding"] = execution["execution_binding"]
    receipt_path = workspace / "selection-receipt.json"
    m.atomic_json(receipt_path, receipt)
    label = aliases[result["selected"]]
    proposal, proof, _ = m.candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix,
                                           current["admissions"][label])
    recorded.update(status="completed", aliases=m.deepcopy(aliases), admissions=m.deepcopy(current["admissions"]),
        input_identity=identity, input_sha256=input_sha, selected_candidate=label,
        record=proof["records"][-1], proposal_sha256=m.canonical_sha(proposal),
        selection_path=output.relative_to(run_dir).as_posix(), selection_sha256=m.file_sha(output),
        receipt_path=receipt_path.relative_to(run_dir).as_posix(), receipt_sha256=m.file_sha(receipt_path))
    m._selected_step(root, run_dir, state, scopes, index, accepted, prefix, recorded)
    return m.deepcopy(recorded)


def rank_candidates(turn, aliases, identity, input_sha):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    index, scope, current = turn.index, turn.scope, turn.current
    state, ledger, is_3b = coordinator.state, coordinator.ledger, coordinator.is_3b
    pm, slice_dispatches, persist = coordinator.pm, coordinator.slice_dispatches, coordinator.persist
    slice_exhausted = coordinator.slice_exhausted
    selection_root, attempts, selection = _recover_ranking(turn, aliases, identity, input_sha)
    while selection is None and len(attempts) < pm.MVG_SELECTION_ATTEMPT_LIMIT:
        if slice_exhausted():
            current["stage"] = "selection-paused"
            state.update(phase="paused-between-slices", selection_status="pending")
            state.pop("selection_block_reason", None)
            persist()
            return None, {
                "run_id": state["run_id"],
                "status": "paused",
                "phase": "paused-between-slices",
                "selection_status": "pending",
                "paused_at": "before_selection",
                "capability_id": scope["capability_id"],
                "scope_index": index,
                "total_invocations": ledger["total_invocations"],
                "new_dispatches": slice_dispatches[0],
            }
        workspace, prompt, complete_wire, number, recorded = _prepare_ranking(
            turn, aliases, identity, selection_root, attempts)
        try:
            selection = _execute_ranking(turn, aliases, identity, input_sha, attempts,
                                         workspace, prompt, complete_wire, number, recorded)
        except m.RunBudgetExhausted:
            raise
        except m.SlicePauseRequested:
            if any(row is recorded for row in attempts):
                recorded["status"] = "paused"
            current["stage"] = "selection-paused"
            state.update(phase="paused-between-slices", selection_status="pending")
            state.pop("selection_block_reason", None)
            persist()
            return None, {
                "run_id": state["run_id"],
                "status": "paused",
                "phase": "paused-between-slices",
                "selection_status": "pending",
                "paused_at": "selection",
                "attempt": number,
                "capability_id": scope["capability_id"],
                "scope_index": index,
                "total_invocations": ledger["total_invocations"],
                "new_dispatches": slice_dispatches[0],
            }
        except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
            if all(row is not recorded for row in attempts):
                raise
            recorded.update(status="failed", error=str(exc))
            if is_3b(state):
                ledger["terminal"] = True
                persist()
                raise
        persist()
    if selection is None:
        if ledger["total_invocations"] >= state.get("mvg.run_invocation_limit", 192):
            raise m.RunBudgetExhausted("run_blocked_budget_exhausted")
        ledger["terminal"] = True
        raise ValueError("capability_selection_bounded_attempts_exhausted:" + str(
            attempts[-1].get("error", "selection_failed") if attempts else "no_attempt"))
    return selection, None
