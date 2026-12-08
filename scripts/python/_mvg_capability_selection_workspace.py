"""Prepare and finalize isolated Capability candidate workspaces."""

from __future__ import annotations

def _prepare_candidate_workspace(m, root, run_dir, workspace, state):
    import plan_mvg as pm
    workspace.mkdir(parents=True, exist_ok=True)
    prepared = workspace / "analysis-input"
    if not prepared.exists():
        m.shutil.copytree(run_dir / "analysis-input", prepared)
    pm._validate_input_freshness(root, workspace, state)


def _compute_candidate_deadline_options(m, state, label, candidate_deadlines, lock):
    from _b_route_planning_runtime import enabled as is_3b
    if not is_3b(state):
        return {}
    with lock:
        remaining = m.remaining_time(state, label)
        if remaining is None:
            return {}
        if int(remaining) < 1:
            raise m.RunBudgetExhausted("b_route_active_time_cannot_fund_worker")
        candidate_deadlines[label] = m._monotonic() + remaining
        return {"timeout_sec": remaining}


def _make_private_worker_state(m, state, label, execution):
    from _b_route_planning_runtime import enabled as is_3b
    private_state = m.deepcopy(state)
    private_state["capability_selection"]["current"] = None
    if is_3b(state):
        private_state["runtime_slot"] = label
        private_state["runtime_execution"] = execution
    private_state.pop("candidate_admissions", None)
    private_state.pop("candidate_attempts", None)
    return private_state


def _run_generate_append(m,
    root, service_state, workspace, *, invoke_factory, budget_root, label,
    reserve, checkpoint, scope_index, accepted, prefix, cost_budget,
    reserve_replacement, slice_exhausted,
):
    from _b_route_3b_segmented_runtime import is_segmented_state, slice_pause_guard
    from _b_route_planning_runtime import enabled as is_3b
    guard = slice_pause_guard(slice_exhausted) if is_segmented_state(service_state) else m.contextlib.nullcontext()
    with guard:
        return m.generate_append(
            root, service_state, workspace,
            invoke_factory=lambda target: invoke_factory(budget_root, target, label),
            before_call=lambda phase, request_identity=None: reserve(phase, label, request_identity),
            checkpoint=checkpoint, scope_index=scope_index, accepted_seed=accepted,
            selected_records=prefix, cost_budget=cost_budget,
            replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(service_state) else None,
        )


def _scope_candidate_call_count(m, ledger, state, scope, current, label):
    cur_gen, cur_exec = m.generation(state), current.get("execution", 1)
    return sum(
        row.get("candidate") == label and row.get("capability_id") == scope["capability_id"]
        and row.get("generation", 1) == cur_gen and row.get("execution", 1) == cur_exec
        for row in ledger.get("calls", [])
    )


def _build_candidate_admission(m,
    root, run_dir, state, ledger, scopes, scope, index, current, accepted, prefix,
    label, workspace, *, result=None, exc=None,
):
    import plan_mvg as pm
    from _b_route_planning_runtime import enabled as is_3b
    base = {
        "candidate": label, "lineage": f"{label}-r{m.generation(state)}",
        "generation": m.generation(state), "execution": current.get("execution", 1),
        "workspace": workspace.relative_to(run_dir).as_posix(),
    }
    if exc is not None:
        if isinstance(exc, m.SlicePauseRequested):
            return {**base, "status": "paused", "errors": [], "append_terminal": False, "retryable": True,
                    "total_invocations": m._scope_candidate_call_count(ledger, state, scope, current, label)}
        if isinstance(exc, (OSError, RuntimeError, ValueError, KeyError, TypeError)):
            admission = {
                **base, "status": "execution-failed",
                "retryable": not is_3b(state) and isinstance(exc, (OSError, RuntimeError)),
                "append_terminal": is_3b(state) or not isinstance(exc, (OSError, RuntimeError)),
                "total_invocations": m._scope_candidate_call_count(ledger, state, scope, current, label),
                "errors": [{"code": "candidate_execution_failed",
                            "error_type": pm.classify_review_error(exc), "detail": str(exc)[:2000]}],
            }
            state["candidate_attempts"][label] = m.deepcopy(admission)
            return admission
        raise exc
    if result.get("status") == "paused":
        return {**base, "status": "paused", "errors": result.get("errors", []),
                "append_terminal": False, "retryable": True, "total_invocations": result["total_invocations"]}
    admission = {**base, "status": result["status"], "errors": result.get("errors", []),
                 "append_terminal": result["status"] != "admitted", "retryable": False,
                 "total_invocations": result["total_invocations"]}
    if admission["status"] == "admitted":
        try:
            for key, name in (("proposal", "proposal.json"), ("proof", "admission-review.json"),
                              ("execution", "admission-execution.json")):
                admission[key + "_path"] = (workspace / name).relative_to(run_dir).as_posix()
                admission[key + "_sha256"] = m.file_sha(workspace / name)
            m.candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission)
            validation = pm.validate_proposal(
                root, state, result["accepted"],
                append_requirement_ids=set(scope["cumulative_requirement_ids"]),
            )
            state["candidate_attempts"].setdefault(label, {}).update(
                status="valid", validation=validation, proposal_sha256=admission["proposal_sha256"])
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as val_exc:
            return m._build_candidate_admission(
                root, run_dir, state, ledger, scopes, scope, index, current, accepted, prefix,
                label, workspace, exc=val_exc)
    return admission


def _finalize_scope_candidate(m, root, run_dir, state, ledger, scopes, index, accepted, prefix, label, admission, persist):
    from _b_route_planning_runtime import enabled as is_3b
    if admission["status"] == "admitted":
        m.candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission)
    elif is_3b(state):
        ledger["terminal"] = True
        state.update(phase="selection-blocked", selection_status="blocked",
                     selection_block_reason="selection_blocked_insufficient_admitted_candidates")
        persist()
        raise ValueError("selection_blocked_insufficient_admitted_candidates")
    row = {"label": label, "admitted": admission["status"] == "admitted", "summary": admission}
    cost_failure = next((item for item in admission.get("errors", []) if isinstance(item, dict)
                         and item.get("code") == "append_stage_cost_budget_insufficient"), None)
    if cost_failure is not None:
        ledger["terminal"] = True
        persist()
        raise ValueError(cost_failure["detail"])
    return row
