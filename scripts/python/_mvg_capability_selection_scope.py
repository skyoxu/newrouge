"""Drive one scope through candidate admission, selection and checkpoint publication."""

from __future__ import annotations

from _mvg_capability_selection_candidates import run_candidates
from _mvg_capability_selection_ranking import rank_candidates


class ScopeSelection:
    def __init__(self, coordinator, scopes, index, accepted, prefix):
        self.coordinator = coordinator
        self.scopes = scopes
        self.index = index
        self.scope = scopes[index]
        self.accepted = accepted
        self.prefix = prefix

    def run(self):
        self.current = self._start()
        proposal = self._adopt()
        if proposal is not None:
            return proposal, None
        self._check_inputs()
        results, pause = run_candidates(self)
        if pause is not None:
            return None, pause
        aliases, identity, input_sha = self._prepare_selection(results)
        selection, pause = rank_candidates(self, aliases, identity, input_sha)
        if pause is not None:
            return None, pause
        return self._publish(selection), None

    def _start(self):
        m = self.coordinator.owner
        coordinator = self.coordinator
        index, scope, accepted = self.index, self.scope, self.accepted
        state, ledger, persist = coordinator.state, coordinator.ledger, coordinator.persist
        current = ledger.get("current")
        if current is None:
            current = {"order_index": index, "capability_id": scope["capability_id"],
                "base_sha256": m.canonical_sha(accepted), "admissions": {}, "selection_attempts": [],
                "execution": ledger.pop("next_execution", 1)}
            ledger["current"] = current
            state["candidate_attempts"] = {}
            state["candidate_admissions"] = {}
        state.update(selection_status="pending", phase="generating-capability")
        state.pop("selection_block_reason", None)
        persist()
        return current


    def _adopt(self):
        m = self.coordinator.owner
        coordinator = self.coordinator
        scopes, index, scope = self.scopes, self.index, self.scope
        prefix, accepted, root = self.prefix, self.accepted, coordinator.root
        run_dir, state, assert_epoch = coordinator.run_dir, coordinator.state, coordinator.assert_epoch
        register_committed, try_adopt, persist = coordinator.register_committed, coordinator.try_adopt, coordinator.persist
        adopted = try_adopt(root, run_dir, state, scope, index, accepted) if m.selected_checkpoint.enabled(state) else None
        if adopted is not None:
            proposal, record, selection = adopted
            pointer = m.selected_checkpoint.prepare_checkpoint(run_dir, state,
                scope["capability_id"], index, accepted, proposal, selection)
            assert_epoch(root, state)
            m._selected_step(root, run_dir, state, scopes, index, accepted, prefix, selection)
            checked_scopes, checked_accepted, checked_prefix = m.verified_prefix(root, run_dir, state)
            if checked_scopes != scopes or checked_accepted != accepted or checked_prefix != prefix:
                raise ValueError("checkpoint_accepted_predecessor_changed")
            m.selected_checkpoint.commit_checkpoint(run_dir, state, pointer, selection, proposal, writer=m.atomic_json)
            prefix.append(record)
            persist()
            register_committed(root, run_dir, state)
            return proposal
        return None


    def _check_inputs(self):
        m = self.coordinator.owner
        coordinator = self.coordinator
        index, current, root = self.index, self.current, coordinator.root
        run_dir, state, pm = coordinator.run_dir, coordinator.state, coordinator.pm
        for label in m.candidate_labels(state):
            existing = m.scope_workspace(run_dir, label, index, m.generation(state), current.get("execution", 1))
            if (existing / "analysis-input").exists():
                pm._validate_input_freshness(root, existing, state)


    def _prepare_selection(self, results):
        m = self.coordinator.owner
        coordinator = self.coordinator
        index, scope, accepted = self.index, self.scope, self.accepted
        current, run_dir, state = self.current, coordinator.run_dir, coordinator.state
        ledger, is_3b, pm = coordinator.ledger, coordinator.is_3b, coordinator.pm
        persist = coordinator.persist
        if sum(row["admitted"] for row in results) != len(m.candidate_labels(state)):
            ledger["terminal"] = any(row["summary"].get("append_terminal") is True for row in results)
            persist()
            if is_3b(state):
                state.update(phase="selection-blocked", selection_status="blocked",
                    selection_block_reason="selection_blocked_insufficient_admitted_candidates")
                persist()
                raise ValueError("selection_blocked_insufficient_admitted_candidates")
            pm._block_selection_for_insufficient_admitted_candidates(run_dir, state, results)
        aliases = current.get("aliases")
        if aliases is None:
            labels = list(m.candidate_labels(state))
            m.random.Random(m.canonical_sha({"run": state["run_id"], "scope": scope})).shuffle(labels)
            aliases = dict(zip(m.alias_keys(state), labels))
            current["aliases"] = aliases
        if set(aliases) != set(m.alias_keys(state)) or set(aliases.values()) != set(m.candidate_labels(state)):
            raise ValueError("capability_selection_aliases_changed")
        identity = m.selection_identity(state, scope, index, accepted, current["admissions"], aliases)
        input_sha = m.canonical_sha(identity)
        if current.get("input_sha256") is not None and (current["input_sha256"] != input_sha
                or current.get("input_identity") != identity):
            raise ValueError("capability_selection_input_identity_changed")
        current.update(input_identity=identity, input_sha256=input_sha)
        state["admitted_candidates"] = list(m.candidate_labels(state))
        state["selection_input_candidates"] = list(m.candidate_labels(state))
        persist()
        return aliases, identity, input_sha


    def _publish(self, selection):
        m = self.coordinator.owner
        coordinator = self.coordinator
        scopes, index, scope = self.scopes, self.index, self.scope
        prefix, accepted, current = self.prefix, self.accepted, self.current
        root, run_dir, state = coordinator.root, coordinator.run_dir, coordinator.state
        ledger, register_committed, persist = coordinator.ledger, coordinator.register_committed, coordinator.persist
        proposal, record = m._selected_step(root, run_dir, state, scopes, index, accepted, prefix, selection)
        if m.selected_checkpoint.enabled(state):
            current["stage"] = "checkpoint-preparing"
            current["checkpoint_preparation"] = {"status": "pending"}
            persist()
            pointer = m.selected_checkpoint.prepare_checkpoint(run_dir, state,
                scope["capability_id"], index, accepted, proposal, selection)
            current["checkpoint_preparation"].update(status="prepared", pointer=pointer)
            persist()
            # Recheck frozen input and all receipts after staging, before visibility.
            m._selected_step(root, run_dir, state, scopes, index, accepted, prefix, selection)
            checked_scopes, checked_accepted, checked_prefix = m.verified_prefix(root, run_dir, state)
            if checked_scopes != scopes or checked_accepted != accepted or checked_prefix != prefix:
                raise ValueError("checkpoint_accepted_predecessor_changed")
            m.selected_checkpoint.commit_checkpoint(run_dir, state, pointer, selection, proposal, writer=m.atomic_json)
        else:
            ledger["selected"].append(selection)
            ledger.update(accepted_sha256=m.canonical_sha(proposal), current=None)
        prefix.append(record)
        m.rebuild_replacement_selections(state, scopes)
        persist()
        register_committed(root, run_dir, state)
        return proposal
