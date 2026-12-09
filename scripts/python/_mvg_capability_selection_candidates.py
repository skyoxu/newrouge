"""Run isolated candidate jobs and publish admission outcomes in scope order."""

from __future__ import annotations

def run_candidates(turn):
    labels = list(turn.coordinator.owner.candidate_labels(turn.coordinator.state))
    if turn.coordinator.effective_workers == 1:
        return _run_serial(turn, labels)
    return _run_parallel(turn, labels)


def _run_serial(turn, ordered_labels):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    scopes, index, scope = turn.scopes, turn.index, turn.scope
    prefix, accepted, current = turn.prefix, turn.accepted, turn.current
    root, run_dir, state = coordinator.root, coordinator.run_dir, coordinator.state
    worker_config, max_workers, effective_workers = coordinator.worker_config, coordinator.max_workers, coordinator.effective_workers
    ledger, is_3b, candidate_deadlines = coordinator.ledger, coordinator.is_3b, coordinator.candidate_deadlines
    slice_dispatches, coord_lock, persist = coordinator.slice_dispatches, coordinator.coord_lock, coordinator.persist
    reserve, reserve_replacement, publish_outcome = coordinator.reserve, coordinator.reserve_replacement, coordinator.publish_outcome
    slice_exhausted = coordinator.slice_exhausted
    results = []
    for label in ordered_labels:
        admission = current["admissions"].get(label)
        if admission is None or admission.get("retryable") is True:
            if slice_exhausted():
                return results, m._pause_between_slices_result(
                    state, ledger, slice_dispatches, paused_at="before_candidate",
                    candidate=label, scope=scope, index=index, persist=persist)
            budget_root = m.candidate_root(run_dir, label, m.generation(state))
            workspace = m.scope_workspace(run_dir, label, index, m.generation(state), current.get("execution", 1))
            def checkpoint(progress, label=label):
                state["candidate_attempts"][label] = {"status": progress["status"],
                    "attempt_count": progress["total_invocations"], "capability_append": {
                        key: m.deepcopy(progress.get(key)) for key in ("order", "completed", "status", "total_invocations", "errors")}}
                persist()
            try:
                m._prepare_candidate_workspace(root, run_dir, workspace, state)
                cost_budget, inline = _serial_callbacks(turn, label, ordered_labels, workspace, budget_root, checkpoint)
                if worker_config is None:
                    result = inline()
                else:
                    from _mvg_capability_worker import run_candidate
                    private_state = m._make_private_worker_state(state, label, current.get("execution", 1))
                    deadline_options = m._compute_candidate_deadline_options(state, label, candidate_deadlines, coord_lock)
                    lifecycle_name = m._resolve_worker_lifecycle_name(workspace, state, label, index, admission)
                    result = run_candidate(workspace / lifecycle_name, {
                        "root": str(root.resolve()), "run_dir": str(run_dir.resolve()),
                        "workspace": str(workspace.resolve()), "state": private_state,
                        "scope_index": index, "accepted_seed": accepted,
                        "selected_records": prefix, "runner": worker_config},
                        reserve=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                        cost_budget=cost_budget, outcome=publish_outcome, inline=inline,
                        replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None,
                        should_pause=slice_exhausted if is_3b(state) else None,
                        **({"child_env": {"NEWROGUE_3B_MAX_WORKERS": str(effective_workers)}}
                           if max_workers is not None else {}),
                        **deadline_options)
                    checkpoint(result)
                admission = m._build_candidate_admission(
                    root, run_dir, state, ledger, scopes, scope, index, current,
                    accepted, prefix, label, workspace, result=result)
            except m.RunBudgetExhausted:
                raise
            except (m.SlicePauseRequested, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                admission = m._build_candidate_admission(
                    root, run_dir, state, ledger, scopes, scope, index, current,
                    accepted, prefix, label, workspace, exc=exc)
            current["admissions"][label] = admission
            state["candidate_admissions"][label] = m.deepcopy(admission)
            if admission["status"] == "paused":
                return results, m._pause_between_slices_result(
                    state, ledger, slice_dispatches, paused_at="candidate",
                    candidate=label, scope=scope, index=index, persist=persist)
            persist()
        results.append(m._finalize_scope_candidate(
            root, run_dir, state, ledger, scopes, index, accepted, prefix, label, admission, persist))
    return results, None


def _serial_callbacks(turn, label, ordered_labels, workspace, budget_root, checkpoint):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    scopes, index, prefix = turn.scopes, turn.index, turn.prefix
    accepted, current, root = turn.accepted, turn.current, coordinator.root
    state, invoke_factory, ledger = coordinator.state, coordinator.invoke_factory, coordinator.ledger
    is_3b, pm, reserve = coordinator.is_3b, coordinator.pm, coordinator.reserve
    reserve_replacement, slice_exhausted = coordinator.reserve_replacement, coordinator.slice_exhausted
    def cost_budget(phase, *, known_evidence_calls=0, label=label):
        remaining_candidates = sum(1 for other in ordered_labels
            if other != label and (current["admissions"].get(other) is None
                or current["admissions"][other].get("retryable") is True))
        return m.scope_cost_budget(phase,
            remaining_run=state.get("mvg.run_invocation_limit", 192) - ledger["total_invocations"],
            remaining_lineage=pm.MVG_CANDIDATE_INVOCATION_LIMIT - ledger["lineage_invocations"][label],
            remaining_candidates=remaining_candidates, known_evidence_calls=known_evidence_calls,
            future_scopes=len(scopes) - index - 1)
    def inline(label=label, workspace=workspace, budget_root=budget_root,
               checkpoint_cb=checkpoint, cost_cb=cost_budget):
        service_state = m.deepcopy(state) if is_3b(state) else state
        if is_3b(state):
            service_state.update(runtime_slot=label, runtime_execution=current.get("execution", 1))
        return m._run_generate_append(
            root, service_state, workspace, invoke_factory=invoke_factory,
            budget_root=budget_root, label=label, reserve=reserve,
            checkpoint=checkpoint_cb, scope_index=index, accepted=accepted,
            prefix=prefix, cost_budget=cost_cb,
            reserve_replacement=reserve_replacement, slice_exhausted=slice_exhausted)
    return cost_budget, inline


def _run_parallel(turn, ordered_labels):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    index, scope, current = turn.index, turn.scope, turn.current
    state, max_new_dispatches, ledger = coordinator.state, coordinator.max_new_dispatches, coordinator.ledger
    slice_dispatches, coord_lock, persist = coordinator.slice_dispatches, coordinator.coord_lock, coordinator.persist
    slice_exhausted = coordinator.slice_exhausted
    results = []
    pending_labels = [
        lbl for lbl in ordered_labels
        if current["admissions"].get(lbl) is None or current["admissions"][lbl].get("retryable") is True
    ]
    if pending_labels and slice_exhausted():
        return results, m._pause_between_slices_result(
            state, ledger, slice_dispatches, paused_at="before_candidate",
            candidate=pending_labels[0], scope=scope, index=index, persist=persist)
    workspaces_by_label, outcomes_by_label, runnable_jobs, deferred_labels = {}, {}, [], []
    if max_new_dispatches is not None:
        with coord_lock:
            remaining_slice = max(1, max_new_dispatches - slice_dispatches[0])
        deferred_labels = pending_labels[remaining_slice:]
        pending_labels = pending_labels[:remaining_slice]

    for label in pending_labels:
        if not _queue_candidate(turn, label, ordered_labels, workspaces_by_label, outcomes_by_label, runnable_jobs):
            break
    _dispatch_jobs(turn, runnable_jobs, outcomes_by_label, deferred_labels)
    return _publish_outcomes(turn, ordered_labels, workspaces_by_label, outcomes_by_label, deferred_labels)


def _queue_candidate(turn, label, ordered_labels, workspaces_by_label, outcomes_by_label, runnable_jobs):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    index, prefix, accepted = turn.index, turn.prefix, turn.accepted
    current, root, run_dir = turn.current, coordinator.root, coordinator.run_dir
    state, worker_config, is_3b = coordinator.state, coordinator.worker_config, coordinator.is_3b
    candidate_deadlines, coord_lock, reserve = coordinator.candidate_deadlines, coordinator.coord_lock, coordinator.reserve
    reserve_replacement, publish_outcome, slice_exhausted = coordinator.reserve_replacement, coordinator.publish_outcome, coordinator.slice_exhausted
    prior_adm = current["admissions"].get(label)
    budget_root = m.candidate_root(run_dir, label, m.generation(state))
    workspace = m.scope_workspace(run_dir, label, index, m.generation(state), current.get("execution", 1))
    workspaces_by_label[label] = workspace
    checkpoint_parallel, cost_budget_parallel, inline_parallel = _parallel_callbacks(
        turn, label, ordered_labels, workspace, budget_root)
    try:
        m._prepare_candidate_workspace(root, run_dir, workspace, state)
        if worker_config is None:
            runnable_jobs.append((label, inline_parallel))
        else:
            from _mvg_capability_worker import run_candidate
            private_state = m._make_private_worker_state(state, label, current.get("execution", 1))
            lifecycle_name = m._resolve_worker_lifecycle_name(workspace, state, label, index, prior_adm)
            def worker_task(label=label, workspace=workspace, lifecycle_name=lifecycle_name,
                            private_state=private_state, cost_cb=cost_budget_parallel,
                            inline_cb=inline_parallel, checkpoint_cb=checkpoint_parallel):
                deadline_options = m._compute_candidate_deadline_options(
                    state, label, candidate_deadlines, coord_lock)
                res = run_candidate(workspace / lifecycle_name, {
                    "root": str(root.resolve()), "run_dir": str(run_dir.resolve()),
                    "workspace": str(workspace.resolve()), "state": private_state,
                    "scope_index": index, "accepted_seed": accepted,
                    "selected_records": prefix, "runner": worker_config},
                    reserve=lambda phase, request_identity=None: reserve(phase, label, request_identity),
                    cost_budget=cost_cb, outcome=publish_outcome, inline=inline_cb,
                    replacement=(lambda **kwargs: reserve_replacement(label, **kwargs)) if is_3b(state) else None,
                    should_pause=slice_exhausted if is_3b(state) else None,
                    child_env={"NEWROGUE_3B_MAX_WORKERS": "1"},
                    **deadline_options)
                checkpoint_cb(res)
                return res
            runnable_jobs.append((label, worker_task))
    except Exception as exc:
        outcomes_by_label[label] = ("err", exc)
        if isinstance(exc, m.RunBudgetExhausted):
            return False
    return True


def _parallel_callbacks(turn, label, ordered_labels, workspace, budget_root):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    scopes, index, scope = turn.scopes, turn.index, turn.scope
    prefix, accepted, current = turn.prefix, turn.accepted, turn.current
    root, state, invoke_factory = coordinator.root, coordinator.state, coordinator.invoke_factory
    ledger, is_3b, pm = coordinator.ledger, coordinator.is_3b, coordinator.pm
    coord_lock, persist, reserve = coordinator.coord_lock, coordinator.persist, coordinator.reserve
    reserve_replacement, slice_exhausted = coordinator.reserve_replacement, coordinator.slice_exhausted
    def checkpoint_parallel(progress, label=label):
        with coord_lock:
            state["candidate_attempts"][label] = {
                "status": progress["status"], "attempt_count": progress["total_invocations"],
                "capability_append": {key: m.deepcopy(progress.get(key))
                    for key in ("order", "completed", "status", "total_invocations", "errors")}}
            persist()
    def cost_budget_parallel(phase, *, known_evidence_calls=0, label=label):
        with coord_lock:
            cur_gen, cur_exec = m.generation(state), current.get("execution", 1)
            other_future_run = 0
            for other in ordered_labels:
                if other == label:
                    continue
                other_adm = current["admissions"].get(other)
                if other_adm is None or other_adm.get("retryable") is True:
                    charged_other = sum(1 for row in ledger.get("calls", [])
                        if row.get("candidate") == other and row.get("capability_id") == scope["capability_id"]
                        and row.get("generation", 1) == cur_gen and row.get("execution", 1) == cur_exec)
                    other_future_run += max(0, (2 + known_evidence_calls) - charged_other)
            budget_doc = m.scope_cost_budget(phase,
                remaining_run=state.get("mvg.run_invocation_limit", 192) - ledger["total_invocations"],
                remaining_lineage=pm.MVG_CANDIDATE_INVOCATION_LIMIT - ledger["lineage_invocations"][label],
                remaining_candidates=0, known_evidence_calls=known_evidence_calls,
                future_scopes=len(scopes) - index - 1)
            budget_doc["future"]["run"] += other_future_run
            return budget_doc
    def inline_parallel(label=label, workspace=workspace, budget_root=budget_root,
                        checkpoint_cb=checkpoint_parallel, cost_cb=cost_budget_parallel):
        from _b_route_3b_segmented_runtime import stage5_worker_cap
        with stage5_worker_cap(1):
            with coord_lock:
                service_state = m.deepcopy(state)
                if is_3b(state):
                    service_state.update(runtime_slot=label, runtime_execution=current.get("execution", 1))
            return m._run_generate_append(
                root, service_state, workspace, invoke_factory=invoke_factory,
                budget_root=budget_root, label=label, reserve=reserve,
                checkpoint=checkpoint_cb, scope_index=index, accepted=accepted,
                prefix=prefix, cost_budget=cost_cb,
                reserve_replacement=reserve_replacement, slice_exhausted=slice_exhausted)
    return checkpoint_parallel, cost_budget_parallel, inline_parallel


def _dispatch_jobs(turn, runnable_jobs, outcomes_by_label, deferred_labels):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    state, effective_workers, is_3b = coordinator.state, coordinator.effective_workers, coordinator.is_3b
    if runnable_jobs and not any(
        tag == "err" and isinstance(val, m.RunBudgetExhausted) for tag, val in outcomes_by_label.values()
    ):
        pool = m.concurrent.futures.ThreadPoolExecutor(max_workers=min(effective_workers, len(runnable_jobs)))
        fut_to_lbl = {}
        try:
            fut_to_lbl = {pool.submit(fn): lbl for lbl, fn in runnable_jobs}
            for fut in m.concurrent.futures.as_completed(fut_to_lbl):
                lbl = fut_to_lbl[fut]
                try:
                    res = fut.result()
                    outcomes_by_label[lbl] = ("ok", res)
                    if is_3b(state) and res.get("status") not in ("admitted", "paused"):
                        for other in fut_to_lbl:
                            other.cancel()
                except m.concurrent.futures.CancelledError:
                    continue
                except Exception as exc:
                    outcomes_by_label[lbl] = ("err", exc)
                    if isinstance(exc, m.RunBudgetExhausted) or (
                        is_3b(state) and not isinstance(exc, m.SlicePauseRequested)
                    ):
                        for other in fut_to_lbl:
                            other.cancel()
        except BaseException:
            for other in fut_to_lbl:
                other.cancel()
            pool.shutdown(wait=True, cancel_futures=True)
            raise
        pool.shutdown(wait=True, cancel_futures=True)
        for lbl, _fn in runnable_jobs:
            if lbl not in outcomes_by_label:
                deferred_labels.append(lbl)


def _publish_outcomes(turn, ordered_labels, workspaces_by_label, outcomes_by_label, deferred_labels):
    m = turn.coordinator.owner
    coordinator = turn.coordinator
    scopes, index, scope = turn.scopes, turn.index, turn.scope
    prefix, accepted, current = turn.prefix, turn.accepted, turn.current
    root, run_dir, state = coordinator.root, coordinator.run_dir, coordinator.state
    ledger, is_3b, slice_dispatches = coordinator.ledger, coordinator.is_3b, coordinator.slice_dispatches
    persist = coordinator.persist
    results = []
    budget_exc, unexpected_exc, paused_candidate = None, None, None
    for label in ordered_labels:
        if label not in outcomes_by_label:
            continue
        tag, payload = outcomes_by_label[label]
        if tag == "err" and isinstance(payload, m.RunBudgetExhausted):
            budget_exc = budget_exc or payload
            continue
        if tag == "err" and not isinstance(
            payload, (m.SlicePauseRequested, OSError, RuntimeError, ValueError, KeyError, TypeError)
        ):
            unexpected_exc = unexpected_exc or payload
            continue
        admission = m._build_candidate_admission(
            root, run_dir, state, ledger, scopes, scope, index, current,
            accepted, prefix, label, workspaces_by_label[label],
            result=payload if tag == "ok" else None,
            exc=payload if tag == "err" else None)
        if admission["status"] == "paused" and paused_candidate is None:
            paused_candidate = label
        current["admissions"][label] = admission
        state["candidate_admissions"][label] = m.deepcopy(admission)
        persist()
    if budget_exc is not None:
        raise budget_exc
    if unexpected_exc is not None:
        raise unexpected_exc
    processed_labels = [lbl for lbl in ordered_labels if lbl in outcomes_by_label]
    if is_3b(state) and any(
        current["admissions"][lbl]["status"] not in ("admitted", "paused") for lbl in processed_labels
    ):
        ledger["terminal"] = True
        state.update(phase="selection-blocked", selection_status="blocked",
                     selection_block_reason="selection_blocked_insufficient_admitted_candidates")
        persist()
        raise ValueError("selection_blocked_insufficient_admitted_candidates")
    paused_at = "candidate"
    if paused_candidate is None and deferred_labels:
        paused_candidate = next(lbl for lbl in ordered_labels if lbl in deferred_labels)
        paused_at = "before_candidate"
    if paused_candidate is not None:
        return results, m._pause_between_slices_result(
            state, ledger, slice_dispatches, paused_at=paused_at,
            candidate=paused_candidate, scope=scope, index=index, persist=persist)
    for label in ordered_labels:
        results.append(m._finalize_scope_candidate(
            root, run_dir, state, ledger, scopes, index, accepted, prefix,
            label, current["admissions"][label], persist))
    return results, None
