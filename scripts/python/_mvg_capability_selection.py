"""Coordinate three admitted increments against one immutable selected prefix."""
from __future__ import annotations

import concurrent.futures
import contextlib
from copy import deepcopy
import os
import random
import shutil
import threading
import time
from pathlib import Path

import _mvg_capability_selection_ledger as _selection_ledger
import _mvg_capability_selection_artifacts as _selection_artifacts
import _mvg_capability_selection_workspace as _selection_workspace
import _mvg_capability_selection_budget as _selection_budget
import _mvg_capability_selection_coordinator as _selection_coordinator
from _plan_mvg_runtime import _LiveModuleProxy
from _planning_skill_common import atomic_json, canonical_sha, file_sha, load_json, parse_model_json, repo_path
from _mvg_capability_generation import capability_scopes, seed_proposal, generate_append, admission_proof
import _mvg_capability_checkpoint as selected_checkpoint
from _mvg_capability_append import RunBudgetExhausted, SlicePauseRequested

_M = _LiveModuleProxy()
_M.bind(globals())

STRATEGY = "capability-local-selection.v1"


def resolve_3b_max_workers(explicit: int | None = None) -> int:
    """Resolve bounded worker concurrency (1..8), defaulting to 1 when unset."""
    return _selection_budget.resolve_3b_max_workers(_M, explicit)


def _selector_recovery_active(state):
    return _selection_budget._selector_recovery_active(_M, state)


def _monotonic():
    return _selection_budget._monotonic(_M)


def remaining_time(state, label=None):
    """Adapt only Capability's original active-time pools; MVG has none."""
    return _selection_budget.remaining_time(_M, state, label)


def funded_timeout(state, label, request, *, deadline_remaining=None):
    """Fund the actual invocation before reserving it; never round time up."""
    return _selection_budget.funded_timeout(_M, state, label, request, deadline_remaining=deadline_remaining)


def campaign_preflight(state, used):
    """Retain prior liabilities and a complete successor before every reserve."""
    return _selection_budget.campaign_preflight(_M, state, used)


def candidate_labels(state):
    from _b_route_planning_runtime import enabled, labels
    if enabled(state):
        return labels(state)
    import plan_mvg as pm
    return pm.MVG_CANDIDATE_LABELS


def alias_keys(state):
    return tuple("ABC"[:len(candidate_labels(state))])


def selection_errors(state, selection, **kwargs):
    from _b_route_planning_runtime import enabled, selection_errors as check
    if enabled(state):
        return check(state, selection)
    import plan_mvg as pm
    return pm.validate_mvg_selection(selection, **kwargs)



def generation(state):
    return _selection_artifacts.generation(_M, state)


def candidate_root(run_dir, label, attempt):
    return _selection_artifacts.candidate_root(_M, run_dir, label, attempt)


def scope_workspace(run_dir, label, index, attempt, execution=1):
    return _selection_artifacts.scope_workspace(_M, run_dir, label, index, attempt, execution)


def frozen_scopes(state, prepared):
    return _selection_artifacts.frozen_scopes(_M, state, prepared)


def _artifact(run_dir, relative, expected):
    return _selection_artifacts._artifact(_M, run_dir, relative, expected)


def candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission, *, check_originals=True):
    """Recheck every selected predecessor and the current admitted increment."""
    return _selection_artifacts.candidate_artifacts(_M, root, run_dir, state, scopes,
                                                    index, accepted, prefix, admission, check_originals=check_originals)


def selection_identity(state, scope, index, base, admissions, aliases):
    return _selection_artifacts.selection_identity(_M, state, scope, index, base, admissions, aliases)


def _selected_step(root, run_dir, state, scopes, index, base, prefix, step, *, check_originals=True):
    return _selection_ledger._selected_step(_M, root, run_dir, state, scopes,
                                            index, base, prefix, step, check_originals=check_originals)


def verified_prefix(root, run_dir, state, *, verify_history=True, recover_counters=True, check_originals=True):
    """Return frozen scope, selected proposal and records without model dispatch."""
    return _selection_ledger.verified_prefix(_M, root, run_dir, state,
                                             verify_history=verify_history, recover_counters=recover_counters, check_originals=check_originals)


def valid_current_candidates(root, run_dir, state):
    return _selection_ledger.valid_current_candidates(_M, root, run_dir, state)


def recovery_available(root, run_dir, state):
    """Terminal budgets never reuse a Knowledge run; valid prefixes can resume."""
    return _selection_ledger.recovery_available(_M, root, run_dir, state)


def verify_published_chain(root, run_dir, state, *, verified=None, proposal=None, check_originals=True):
    """Require the selected prefix and published proof to describe one chain."""
    return _selection_ledger.verify_published_chain(_M, root, run_dir, state,
                                                    verified=verified, proposal=proposal, check_originals=check_originals)


def scope_cost_budget(phase, *, remaining_run, remaining_lineage, remaining_candidates,
                      known_evidence_calls, future_scopes):
    """Only the current accepted base can establish a hard call lower bound."""
    return _selection_budget.scope_cost_budget(_M, phase, remaining_run=remaining_run, remaining_lineage=remaining_lineage,
                                               remaining_candidates=remaining_candidates, known_evidence_calls=known_evidence_calls, future_scopes=future_scopes)


def selector_cost_preflight(path, *, remaining_run, lineage_invocations, future_scopes, state=None):
    """Future bases may permit zero-call adoption; recheck on entering each scope."""
    return _selection_budget.selector_cost_preflight(_M, path, remaining_run=remaining_run,
                                                     lineage_invocations=lineage_invocations, future_scopes=future_scopes, state=state)


def generate_selected_capabilities(
    root,
    run_dir,
    state,
    *,
    backend,
    invoke_factory,
    selector_factory,
    worker_config=None,
    max_new_dispatches=None,
    pause_after_sec=None,
    max_workers=None,
):
    disk = load_json(run_dir / "run.json", None)
    if isinstance(disk, dict) and disk != state:
        raise ValueError("capability_coordinator_state_changed")
    return _generate_selected_capabilities(
        root,
        run_dir,
        state,
        backend=backend,
        invoke_factory=invoke_factory,
        selector_factory=selector_factory,
        worker_config=worker_config,
        max_new_dispatches=max_new_dispatches,
        pause_after_sec=pause_after_sec,
        max_workers=max_workers,
    )


def _pause_between_slices_result(state, ledger, slice_dispatches, *, paused_at, candidate, scope, index, persist):
    state.update(phase="paused-between-slices", selection_status="pending")
    state.pop("selection_block_reason", None)
    persist()
    return {
        "run_id": state["run_id"], "status": "paused", "phase": "paused-between-slices",
        "selection_status": "pending", "paused_at": paused_at, "candidate": candidate,
        "capability_id": scope["capability_id"], "scope_index": index,
        "total_invocations": ledger["total_invocations"], "new_dispatches": slice_dispatches[0],
    }


def _prepare_candidate_workspace(root, run_dir, workspace, state):
    return _selection_workspace._prepare_candidate_workspace(_M, root, run_dir, workspace, state)


def _resolve_worker_lifecycle_name(workspace, state, label, index, prior_adm):
    lifecycle_name = "lifecycle"
    if state.get("b_route_review_recovery") and label == "candidate-1" and index == 0:
        lifecycle_name = "lifecycle-review-recovery-" + str(state.get("b_route_review_worker_attempt", 1))
    if state.get("b_route_synthesis_recovery") and label == "candidate-2" and index == 0:
        lifecycle_name = "lifecycle-synthesis-recovery-1"
    if state.get("b_route_partial_generation_recovery") and label == "candidate-2" and index == 0:
        lifecycle_name = "lifecycle-input-budget-recovery-1"
    if state.get("b_route_input_path_recovery") and label == "candidate-2" and index == 0:
        lifecycle_name = "lifecycle-p1"
    if state.get("b_route_mvg_synthesis_recovery") and label == "candidate-2" and index == 0:
        from _b_route_mvg_synthesis_recovery import NAMESPACE
        lifecycle_name = "lifecycle-" + NAMESPACE
    if lifecycle_name == "lifecycle" and (workspace / lifecycle_name).exists():
        local_ledger_path = workspace / "capability-append/append-ledger.json"
        local_ledger = load_json(local_ledger_path, {}) if local_ledger_path.is_file() else {}
        clean_pause = (
            state.get("phase") == "paused-between-slices"
            or local_ledger.get("status") == "paused"
            or (isinstance(prior_adm, dict) and prior_adm.get("status") == "paused")
        )
        if clean_pause:
            slice_idx = 2
            while (workspace / f"{lifecycle_name}-s{slice_idx}").exists():
                slice_idx += 1
            lifecycle_name = f"{lifecycle_name}-s{slice_idx}"
    return lifecycle_name


def _compute_candidate_deadline_options(state, label, candidate_deadlines, lock):
    return _selection_workspace._compute_candidate_deadline_options(_M, state, label, candidate_deadlines, lock)


def _make_private_worker_state(state, label, execution):
    return _selection_workspace._make_private_worker_state(_M, state, label, execution)


def _run_generate_append(
    root, service_state, workspace, *, invoke_factory, budget_root, label,
    reserve, checkpoint, scope_index, accepted, prefix, cost_budget,
    reserve_replacement, slice_exhausted,
):
    return _selection_workspace._run_generate_append(_M, root, service_state, workspace, invoke_factory=invoke_factory, budget_root=budget_root, label=label, reserve=reserve,
                                                     checkpoint=checkpoint, scope_index=scope_index, accepted=accepted, prefix=prefix, cost_budget=cost_budget, reserve_replacement=reserve_replacement, slice_exhausted=slice_exhausted)


def _scope_candidate_call_count(ledger, state, scope, current, label):
    return _selection_workspace._scope_candidate_call_count(_M, ledger, state, scope, current, label)


def _build_candidate_admission(
    root, run_dir, state, ledger, scopes, scope, index, current, accepted, prefix,
    label, workspace, *, result=None, exc=None,
):
    return _selection_workspace._build_candidate_admission(_M, root, run_dir, state, ledger, scopes, scope, index,
                                                           current, accepted, prefix, label, workspace, result=result, exc=exc)


def _finalize_scope_candidate(root, run_dir, state, ledger, scopes, index, accepted, prefix, label, admission, persist):
    return _selection_workspace._finalize_scope_candidate(_M, root, run_dir, state, ledger, scopes,
                                                          index, accepted, prefix, label, admission, persist)


def _generate_selected_capabilities(
    root,
    run_dir,
    state,
    *,
    backend,
    invoke_factory,
    selector_factory,
    worker_config=None,
    max_new_dispatches=None,
    pause_after_sec=None,
    max_workers=None,
):
    import plan_mvg as pm
    from _b_route_planning_runtime import enabled as is_3b
    effective_workers = resolve_3b_max_workers(max_workers)
    if is_3b(state) and state.get("selection_status") == "selected":
        verified = verified_prefix(root, run_dir, state, recover_counters=False)
        verify_published_chain(root, run_dir, state, verified=verified)
        return {"run_id": state["run_id"], "proposal_sha256": file_sha(run_dir / "proposal.json"),
            "selected": state["selected_candidate"], "candidate_count": len(candidate_labels(state)), "capability_count": len(verified[0])}
    scopes = frozen_scopes(state, run_dir / "analysis-input")
    seed = seed_proposal(state, run_dir / "analysis-input")
    ledger = state.setdefault("capability_selection", {
        "binding": canonical_sha({"strategy": STRATEGY, "scopes": scopes, "seed": seed}),
        "order": [scope["capability_id"] for scope in scopes], "selected": [],
        "accepted_sha256": canonical_sha(seed), "current": None, "total_invocations": 0,
        "lineage_invocations": {label: 0 for label in candidate_labels(state)}})
    if selected_checkpoint.enabled(state) and not ledger["selected"]:
        ledger.setdefault("checkpoint_head", None)
    from _mvg_capability_recovery import bind_epoch, assert_epoch, register_committed, try_adopt
    if selected_checkpoint.enabled(state):
        bind_epoch(root, state)

    started = _monotonic()
    initial_active = state.get("active_elapsed_seconds", 0)
    candidate_deadlines = {}
    slice_dispatches = [0]
    coord_lock = threading.RLock()

    coordinator = _selection_coordinator.SelectionCoordinator(
        owner=_M,
        root=root, run_dir=run_dir, state=state,
        backend=backend, invoke_factory=invoke_factory, selector_factory=selector_factory,
        worker_config=worker_config, max_new_dispatches=max_new_dispatches, pause_after_sec=pause_after_sec,
        max_workers=max_workers, effective_workers=effective_workers, ledger=ledger,
        is_3b=is_3b, pm=pm, assert_epoch=assert_epoch,
        register_committed=register_committed, try_adopt=try_adopt, started=started,
        initial_active=initial_active, candidate_deadlines=candidate_deadlines, slice_dispatches=slice_dispatches,
        coord_lock=coord_lock,
    )
    return coordinator.run(seed)


def rebuild_replacement_selections(state, scopes):
    """Recover this derived projection from committed checkpoints, never from attempts."""
    return _selection_ledger.rebuild_replacement_selections(_M, state, scopes)
