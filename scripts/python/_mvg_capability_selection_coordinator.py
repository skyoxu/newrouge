"""Coordinate Capability selection across durable scope checkpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from _mvg_capability_selection_scope import ScopeSelection


@dataclass
class SelectionCoordinator:
    owner: Any
    root: Any
    run_dir: Any
    state: Any
    backend: Any
    invoke_factory: Any
    selector_factory: Any
    worker_config: Any
    max_new_dispatches: Any
    pause_after_sec: Any
    max_workers: Any
    effective_workers: Any
    ledger: Any
    is_3b: Any
    pm: Any
    assert_epoch: Any
    register_committed: Any
    try_adopt: Any
    started: Any
    initial_active: Any
    candidate_deadlines: Any
    slice_dispatches: Any
    coord_lock: Any

    def slice_exhausted(self):
        m = self.owner
        state, max_new_dispatches, pause_after_sec = self.state, self.max_new_dispatches, self.pause_after_sec
        is_3b, started, slice_dispatches = self.is_3b, self.started, self.slice_dispatches
        coord_lock = self.coord_lock
        with coord_lock:
            if not is_3b(state):
                return False
            if max_new_dispatches is not None and slice_dispatches[0] >= max_new_dispatches:
                return True
            if pause_after_sec is not None and (m._monotonic() - started) >= pause_after_sec:
                return True
            return False


    def persist(self):
        m = self.owner
        root, run_dir, state = self.root, self.run_dir, self.state
        backend, ledger, is_3b = self.backend, self.ledger, self.is_3b
        pm, assert_epoch, started = self.pm, self.assert_epoch, self.started
        initial_active, coord_lock = self.initial_active, self.coord_lock
        with coord_lock:
            if is_3b(state):
                state["active_elapsed_seconds"] = initial_active + m._monotonic() - started
            if state.get("recovery"):
                assert_epoch(root, state)
            m.atomic_json(run_dir / "run.json", state)
            try:
                execution = m.load_json(run_dir / "model-execution.json", {})
            except (OSError, ValueError, UnicodeError) as exc:
                execution = {"previous_receipt_error": pm._compact_exception_message(exc)}
            if not isinstance(execution, dict):
                execution = {"previous_receipt_error": "model-execution.json was not an object"}
            execution.update({
                "schema_version": "newrouge.mvg-planning-model-execution.v1", "backend": backend,
                "strategy": m.STRATEGY, "capability_selection": ledger,
                "candidate_attempts": state.get("candidate_attempts", {}),
                "selection_status": state.get("selection_status", "pending"),
                "selection_error": state.get("selection_block_reason"),
                "total_invocations": ledger["total_invocations"],
                "lineage_invocations": ledger["lineage_invocations"]})
            execution["dispatch_receipts"] = [m.load_json(run_dir / "dispatch-receipts" /
                f"dispatch-{row['number']}.json", row) for row in ledger.get("calls", [])]
            m.atomic_json(run_dir / "model-execution.json", execution)


    def reserve(self, phase, label=None, request_identity=None, publish=None):
        m = self.owner
        root, run_dir, state = self.root, self.run_dir, self.state
        ledger, is_3b, pm = self.ledger, self.is_3b, self.pm
        candidate_deadlines, slice_dispatches, coord_lock = self.candidate_deadlines, self.slice_dispatches, self.coord_lock
        persist, slice_exhausted = self.persist, self.slice_exhausted
        with coord_lock:
            if m._selector_recovery_active(state) and (phase != "selection" or label is not None):
                raise ValueError("b_route_selector_recovery_no_candidate_dispatch")
            # Atomic slice-limit re-check under coord_lock: concurrent candidates can never
            # obtain a reservation (or increment slice_dispatches) past max_new_dispatches.
            if slice_exhausted():
                raise m.SlicePauseRequested("b_route_slice_pause_requested")
            request = m.deepcopy(request_identity)
            if is_3b(state):
                if not isinstance(request, dict):
                    raise ValueError("b_route_dispatch_request_identity_required")
                request["timeout_sec"] = m.funded_timeout(state, label, request, deadline_remaining=
                    candidate_deadlines[label] - m._monotonic() if label in candidate_deadlines else None)
                if phase == "selection":
                    request["selection_input_sha256"] = ledger["current"]["input_sha256"]
                request["request_sha256"] = m.canonical_sha({k: v for k, v in request.items() if k != "request_sha256"})
            limit = state.get("mvg.run_invocation_limit", 192)
            m.campaign_preflight(state, ledger["total_invocations"])
            if type(limit) is not int or limit <= 0:
                raise ValueError("mvg_run_invocation_limit_invalid")
            if ledger["total_invocations"] >= limit:
                raise m.RunBudgetExhausted("run_blocked_budget_exhausted")
            if label is not None and ledger["lineage_invocations"][label] >= 64:
                from _mvg_capability_append import AppendBudgetExhausted
                raise AppendBudgetExhausted("capability_append_invocation_budget_exhausted")
            next_number = ledger["total_invocations"] + 1
            receipt = {"number": next_number, "phase": phase, "candidate": label,
                "capability_id": ledger["current"]["capability_id"], "run_id": state["run_id"],
                "lineage": f"{label}-r{m.generation(state)}" if label else None,
                "generation": m.generation(state),
                "execution": (ledger.get("current") or {}).get("execution", 1),
                "reservation_id": state["run_id"] + ":dispatch:" + str(next_number),
                "reserved_at_utc": pm.now(), "status": "reserved"}
            if request_identity is not None:
                receipt["request_identity"] = request
            if m._selector_recovery_active(state):
                from _b_route_selector_recovery import authorize_selector_reservation
                authorize_selector_reservation(root, state, phase=phase, candidate=label,
                    request_identity=request, reservation=receipt)
            ledger["total_invocations"] = next_number
            slice_dispatches[0] += 1
            if label is not None:
                ledger["lineage_invocations"][label] += 1
            ledger.setdefault("calls", []).append(receipt)
            if publish is not None:
                publish(receipt)
            persist()
            if label is not None:
                charged = [row for row in ledger["calls"] if row.get("candidate") == label
                           and row.get("generation", 1) == m.generation(state)]
                m.atomic_json(m.candidate_root(run_dir, label, m.generation(state)) / "lineage-execution.json", {
                    "candidate": label, "lineage": f"{label}-r{m.generation(state)}",
                    "model_invocation_count": len(charged),
                    "reservation_ids": [row.get("reservation_id") for row in charged]})
            return m.deepcopy(receipt)


    def reserve_replacement(self, label, *, context, issue):
        state, coord_lock, persist = self.state, self.coord_lock, self.persist
        with coord_lock:
            from _b_route_planning_runtime import replacement_reservation
            value = replacement_reservation(state, label, context, issue)
            persist()
            return value


    def publish_outcome(self, reservation_id, outcome):
        m = self.owner
        run_dir, ledger, coord_lock = self.run_dir, self.ledger, self.coord_lock
        persist = self.persist
        with coord_lock:
            matches = [row for row in ledger.get("calls", []) if row["reservation_id"] == reservation_id]
            if len(matches) != 1 or matches[0].get("outcome") is not None:
                raise ValueError("worker_outcome_reservation_changed")
            row = matches[0]
            row["outcome"] = m.deepcopy(outcome)
            persist()
            m.atomic_json(run_dir / "dispatch-receipts" / f"dispatch-{row['number']}.json",
                {**{key: value for key, value in row.items() if key != "outcome"}, **outcome})
            return True


    def _load_frontier(self):
        m = self.owner
        root, run_dir, state = self.root, self.run_dir, self.state
        worker_config, ledger, is_3b = self.worker_config, self.ledger, self.is_3b
        pm, register_committed, persist = self.pm, self.register_committed, self.persist
        # A new execution restores only selected commit points. Keep all old
        # candidate/repair/ranking files and charges as immutable audit.
        # The checkpoint protocol owns worker interruption recovery for new
        # runs.  A legacy run has no hash-bound checkpoint and must retain its
        # persisted current prefix so the historical resume path can replay
        # completed local evidence without dispatching fresh model calls.
        if (not is_3b(state) and worker_config is not None and ledger.get("current") is not None
                and m.selected_checkpoint.enabled(state)
                and not ledger.get("terminal")):
            ledger["next_execution"] = (ledger["current"].get("execution", 1) + 1)
            ledger["current"] = None
            ledger.pop("terminal", None)
        scopes, accepted, prefix = m.verified_prefix(root, run_dir, state)
        m.rebuild_replacement_selections(state, scopes)
        persist()
        register_committed(root, run_dir, state)
        if ledger.get("terminal") is True:
            if state.get("selection_block_reason") == "run_blocked_budget_exhausted":
                raise m.RunBudgetExhausted("run_blocked_budget_exhausted")
            current = ledger.get("current") or {}
            if state.get("selection_block_reason") == "selection_blocked_insufficient_admitted_candidates":
                results = [{"label": label, "admitted": row.get("status") == "admitted", "summary": row}
                           for label, row in current.get("admissions", {}).items()]
                if is_3b(state):
                    state.update(phase="selection-blocked", selection_status="blocked",
                        selection_block_reason="selection_blocked_insufficient_admitted_candidates")
                    persist()
                    raise ValueError("selection_blocked_insufficient_admitted_candidates")
                pm._block_selection_for_insufficient_admitted_candidates(run_dir, state, results)
            raise ValueError(str(state.get("selection_block_reason") or "capability_selection_terminal"))
        if state.get("selection_status") == "selected":
            m.verify_published_chain(root, run_dir, state)
        # Reject all admitted current evidence before allowing any other model call.
        m.valid_current_candidates(root, run_dir, state)
        return scopes, accepted, prefix


    def _publish_chain(self, seed, scopes, prefix, accepted):
        m = self.owner
        root, run_dir, state = self.root, self.run_dir, self.state
        ledger, is_3b, pm = self.ledger, self.is_3b, self.pm
        persist = self.persist
        proof = m.admission_proof(state, seed, scopes, prefix, accepted)
        errors = pm.candidate_admission_errors(root, state, accepted, proof)
        if errors:
            raise ValueError("capability_selection_final_admission_invalid:" + str(errors))
        selected_costs = {}
        for step in ledger["selected"]:
            if step.get("kind") == "adoption":
                continue
            label = step["selected_candidate"]
            selected_costs[label] = selected_costs.get(label, 0) + step["admissions"][label]["total_invocations"]
        execution = {"schema_version": "newrouge.mvg-capability-admission-execution.v1",
            "analysis_identity_sha256": state["analysis_identity_sha256"], "proposal_sha256": m.canonical_sha(accepted),
            "semantic_review_sha256": m.canonical_sha(proof), "records_sha256": m.canonical_sha(prefix),
            "total_invocations": sum(selected_costs.values()), "lineage_invocations": selected_costs}
        if is_3b(state):
            from _b_route_planning_runtime import aggregate_execution
            execution = aggregate_execution(state, accepted, proof, sum(selected_costs.values()), selected_costs)
        workspace = run_dir / "accepted-chain"
        if m.generation(state) > 1:
            workspace /= f"generation-{m.generation(state)}"
        m.atomic_json(workspace / "admission-review.json", proof)
        m.atomic_json(workspace / "admission-execution.json", execution)
        m.atomic_json(workspace / "proposal.json", accepted)
        m.atomic_json(run_dir / "proposal.json", accepted)
        state.update(phase="generated", selection_status="selected", selected_candidate="winner-chain",
            selected_admission_review={"path": (workspace / "admission-review.json").relative_to(root).as_posix(),
                "execution_path": (workspace / "admission-execution.json").relative_to(root).as_posix(),
                "proposal_sha256": m.canonical_sha(accepted), "proof_sha256": m.file_sha(workspace / "admission-review.json"),
                "execution_sha256": m.file_sha(workspace / "admission-execution.json")})
        state.pop("selection_block_reason", None)
        persist()
        from _mvg_global_audit import audit
        if not is_3b(state):
            audit(root, run_dir, state)
        return {"run_id": state["run_id"], "proposal_sha256": m.file_sha(run_dir / "proposal.json"),
                "selected": "winner-chain", "candidate_count": len(m.candidate_labels(state)), "capability_count": len(scopes)}


    def run(self, seed):
        m = self.owner
        state, ledger, pm = self.state, self.ledger, self.pm
        persist = self.persist
        try:
            scopes, accepted, prefix = self._load_frontier()
            for index in range(len(prefix), len(scopes)):
                proposal, pause = ScopeSelection(self, scopes, index, accepted, prefix).run()
                if pause is not None:
                    return pause
                accepted = proposal
            return self._publish_chain(seed, scopes, prefix, accepted)
        except m.selected_checkpoint.CheckpointCommitOutcomeUnknown:
            # Only sidecar evidence is safe when the authoritative replace outcome is unknown.
            raise
        except m.RunBudgetExhausted:
            ledger["terminal"] = True
            state.update(phase="run_blocked_budget_exhausted", selection_status="blocked",
                selection_block_reason="run_blocked_budget_exhausted")
            persist()
            raise
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            current = ledger.get("current") or {}
            if current.get("stage") == "checkpoint-preparing":
                current.setdefault("checkpoint_preparation", {}).update(status="failed", reason=str(exc)[:2000])
                if isinstance(exc, ValueError):
                    ledger["terminal"] = True
            if current.get("stage") == "selection-preparing":
                current["preparation_error"] = {"code": "selection_preparation_failed",
                    "error_type": pm.classify_review_error(exc), "detail": str(exc)[:2000]}
                ledger["terminal"] = True
            if state.get("selection_block_reason") != "selection_blocked_insufficient_admitted_candidates":
                state.update(phase="selection-blocked", selection_status="blocked", selection_block_reason=str(exc))
            persist()
            raise
