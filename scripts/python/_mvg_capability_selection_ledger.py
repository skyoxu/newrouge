"""Verify selected Capability chains, reservations and recovery state."""

from __future__ import annotations

def _selected_step(m, root, run_dir, state, scopes, index, base, prefix, step, *, check_originals=True):
    import plan_mvg as pm
    if step.get("kind") == "adoption":
        from _mvg_capability_append import merge_append
        from _mvg_capability_recovery import verify_adoption_record
        record = step["record"]
        if scopes[index].get("unit_kind") == "governed_planning_closure":
            from _b_route_completed_reuse import replay_delta
            proposal = replay_delta(root, state, run_dir / "analysis-input", base, record["delta"], scopes[index],
                check_originals=check_originals)
        else:
            proposal = merge_append(base, record["delta"], scopes[index])
        verify_adoption_record(root, state, run_dir / "analysis-input", scopes[index], base,
            proposal, record, check_originals=check_originals)
        if (record.get("scope") != scopes[index] or record.get("base_sha256") != m.canonical_sha(base)
                or record.get("proposal_sha256") != m.canonical_sha(proposal)
                or record.get("record_sha256") != m.canonical_sha({key: value for key, value in record.items()
                    if key != "record_sha256"}) or step.get("proposal_sha256") != m.canonical_sha(proposal)
                or step.get("receipt_path") != record["adoption"]["path"]
                or step.get("receipt_sha256") != record["adoption"]["sha256"]):
            raise ValueError("adoption_selected_record_changed")
        return proposal, record
    aliases = step["aliases"]
    if set(aliases) != set(m.alias_keys(state)) or set(aliases.values()) != set(m.candidate_labels(state)):
        raise ValueError("capability_selection_aliases_changed")
    proposals = {}
    proofs = {}
    for label in m.candidate_labels(state):
        if step["admissions"][label].get("candidate") != label:
            raise ValueError("capability_selection_candidate_slot_changed")
        proposals[label], proofs[label], _ = m.candidate_artifacts(
            root, run_dir, state, scopes, index, base, prefix, step["admissions"][label], check_originals=check_originals)
    identity = m.selection_identity(state, scopes[index], index, base, step["admissions"], aliases)
    if identity != step.get("input_identity") or m.canonical_sha(identity) != step.get("input_sha256"):
        raise ValueError("capability_selection_input_identity_changed")
    output = m._artifact(run_dir, step["selection_path"], step["selection_sha256"])
    receipt_path = m._artifact(run_dir, step["receipt_path"], step["receipt_sha256"])
    comparison_workspace = receipt_path.parent
    pm._validate_input_freshness(root, comparison_workspace, state, check_originals=check_originals)
    if m.load_json(comparison_workspace / "accepted-seed.json", None) != base:
        raise ValueError("capability_selection_comparison_seed_changed")
    for alias, label in aliases.items():
        if m.load_json(comparison_workspace / f"{alias}.json", None) != proposals[label]:
            raise ValueError("capability_selection_comparison_candidate_changed")
    selection, receipt = m.load_json(output, {}), m.load_json(receipt_path, {})
    errors = m.selection_errors(state, selection, candidate_labels=set(m.candidate_labels(state)),
        incumbent_present=False, alias_mapping=aliases, viable_labels=set(m.candidate_labels(state)))
    errors += pm.validate_selection_execution_receipt(state, selection, receipt,
        selection_input_sha256=m.canonical_sha(identity), output_sha256=m.file_sha(output),
        expected_attempt=step["attempt"])
    if state.get("input_stage") != "3b" and (receipt.get("runner_receipt") or {}).get("output_sha256") != m.file_sha(output):
        errors.append("capability_selection_runner_output_changed")
    from _b_route_planning_runtime import enabled, verify_call
    if enabled(state):
        from _b_route_planning_runtime import verify_selector_reservation
        verify_selector_reservation(run_dir, state, scopes[index], index, step, receipt, comparison_workspace, output,
            check_originals=check_originals)
        if m.canonical_sha(verify_call(receipt["execution_binding"])) != m.canonical_sha(selection):
            errors.append("b_route_selector_execution_changed")
    label = aliases.get(selection.get("selected"))
    if errors or label != step.get("selected_candidate"):
        raise ValueError("capability_selection_receipt_invalid:" + str(errors))
    record = proofs[label]["records"][-1]
    if step.get("record") != record or step.get("proposal_sha256") != m.canonical_sha(proposals[label]):
        raise ValueError("capability_selection_selected_record_changed")
    return proposals[label], record


def verified_prefix(m, root, run_dir, state, *, verify_history=True, recover_counters=True, check_originals=True):
    """Return frozen scope, selected proposal and records without model dispatch."""
    import plan_mvg as pm
    pm._validate_input_freshness(root, run_dir, state, check_originals=check_originals)
    scopes = m.frozen_scopes(state, run_dir / "analysis-input")
    seed = m.seed_proposal(state, run_dir / "analysis-input")
    ledger = state.get("capability_selection") or {}
    if check_originals and state.get("recovery"):
        from _mvg_capability_recovery import assert_active_chain
        assert_active_chain(root, state, run_dir)
    from _mvg_global_audit import verify_reopen_history
    if verify_history:
        verify_reopen_history(root, run_dir, state, check_originals=check_originals)
    binding = m.canonical_sha({"strategy": m.STRATEGY, "scopes": scopes, "seed": seed})
    if ledger.get("binding") != binding or ledger.get("order") != [scope["capability_id"] for scope in scopes]:
        raise ValueError("capability_selection_frozen_scope_changed")
    calls = _verify_lineage_counters(m, root, run_dir, state, ledger, recover_counters, check_originals)
    selected = ledger.get("selected", [])
    if not isinstance(selected, list) or len(selected) > len(scopes):
        raise ValueError("capability_selection_prefix_length_invalid")
    accepted, records = m.deepcopy(seed), []
    predecessor = None
    for index, step in enumerate(selected):
        base = accepted
        try:
            accepted, record = m._selected_step(root, run_dir, state, scopes, index, accepted, records, step,
                                               check_originals=check_originals)
            if m.selected_checkpoint.enabled(state):
                accepted = m.selected_checkpoint.verify_checkpoint(run_dir, state, scopes[index]["capability_id"],
                    index, base, accepted, step, predecessor)
                predecessor = step["checkpoint"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if m.selected_checkpoint.enabled(state):
                m.selected_checkpoint.record_failure(run_dir, state, step, exc,
                    expected={"checkpoint": step.get("checkpoint"), "base_sha256": m.canonical_sha(base)},
                    actual={"selection": step, "predecessor": predecessor}, hash_subject="selected_step_binding")
            raise
        records.append(record)
    if m.selected_checkpoint.enabled(state) and ("checkpoint_head" not in ledger
            or m.canonical_sha(ledger["checkpoint_head"]) != m.canonical_sha(predecessor)):
        exc = ValueError("checkpoint_head_changed")
        m.selected_checkpoint.record_failure(run_dir, state, selected[-1] if selected else {}, exc,
            expected=predecessor, actual=ledger.get("checkpoint_head"), hash_subject="checkpoint_head")
        raise exc
    if ledger.get("accepted_sha256") != m.canonical_sha(accepted):
        exc = ValueError("capability_selection_accepted_base_changed")
        if m.selected_checkpoint.enabled(state):
            m.selected_checkpoint.record_failure(run_dir, state, selected[-1] if selected else {}, exc,
                expected=m.canonical_sha(accepted),
                actual=ledger.get("accepted_sha256"), hash_subject="accepted_projection_hash")
        raise exc
    _verify_current_prefix(m, root, run_dir, state, ledger, scopes, selected, accepted, records,
                           calls, recover_counters, check_originals)
    return scopes, accepted, records


def valid_current_candidates(m, root, run_dir, state):
    import plan_mvg as pm
    scopes, accepted, prefix = m.verified_prefix(root, run_dir, state)
    ledger = state["capability_selection"]
    current = ledger.get("current")
    if current is None:
        if len(prefix) == len(scopes) and state.get("selection_status") == "selected":
            m.verify_published_chain(root, run_dir, state)
            return list(m.candidate_labels(state))
        return []
    valid = []
    for label, admission in current.get("admissions", {}).items():
        if label not in m.candidate_labels(state) or admission.get("status") != "admitted":
            continue
        if admission.get("candidate") != label:
            raise ValueError("capability_selection_candidate_slot_changed")
        m.candidate_artifacts(root, run_dir, state, scopes, len(prefix), accepted, prefix, admission)
        valid.append(label)
    return sorted(valid)


def recovery_available(m, root, run_dir, state):
    """Terminal budgets never reuse a Knowledge run; valid prefixes can resume."""
    if state.get("capability_selection", {}).get("terminal") is True:
        return False
    _, _, prefix = m.verified_prefix(root, run_dir, state)
    current = state["capability_selection"].get("current") or {}
    candidates = m.valid_current_candidates(root, run_dir, state)
    return bool(prefix or candidates or any(row.get("retryable") is True
        for row in current.get("admissions", {}).values()))


def verify_published_chain(m, root, run_dir, state, *, verified=None, proposal=None, check_originals=True):
    """Require the selected prefix and published proof to describe one chain."""
    import plan_mvg as pm
    from _mvg_planning_review import review_execution_errors
    scopes, accepted, records = verified if verified is not None else m.verified_prefix(
        root, run_dir, state, check_originals=check_originals)
    published = m.load_json(run_dir / "proposal.json", {}) if proposal is None else proposal
    if len(records) != len(scopes) or published != accepted:
        raise ValueError("capability_selection_published_proposal_changed")
    selected = state.get("selected_admission_review") or {}
    paths = []
    for key, name in (("proof", "path"), ("execution", "execution_path")):
        path = m.repo_path(root, selected.get(name, ""))
        if (not path.is_relative_to(run_dir.resolve()) or not path.is_file()
                or m.file_sha(path) != selected.get(key + "_sha256")):
            raise ValueError("capability_selection_published_proof_changed")
        paths.append(path)
    proof, execution = (m.load_json(path, {}) for path in paths)
    expected_proof = m.admission_proof(state, m.seed_proposal(state, run_dir / "analysis-input"), scopes, records, accepted)
    errors = pm.candidate_admission_errors(root, state, accepted, proof, check_originals=check_originals)
    errors += review_execution_errors(state, accepted, execution, proof)
    totals = {}
    for step in state["capability_selection"]["selected"]:
        if step.get("kind") == "adoption":
            continue
        label = step["selected_candidate"]
        totals[label] = totals.get(label, 0) + step["admissions"][label]["total_invocations"]
    if execution.get("lineage_invocations") != totals or execution.get("total_invocations") != sum(totals.values()):
        errors.append("capability_selection_execution_aggregate_invalid")
    if proof != expected_proof or errors or selected.get("proposal_sha256") != m.canonical_sha(accepted):
        raise ValueError("capability_selection_published_chain_invalid:" + str(errors))


def rebuild_replacement_selections(m, state, scopes):
    """Recover this derived projection from committed checkpoints, never from attempts."""
    for reopened in state.get("reopen_history", []):
        reopened["replacement_selections"] = [{"capability_id": scopes[position]["capability_id"],
            "selected_candidate": step["selected_candidate"], "checkpoint": m.deepcopy(step["checkpoint"])}
            for position, step in enumerate(state["capability_selection"]["selected"])
            if (step.get("generation", 1) if step.get("kind") == "adoption" else
                step["admissions"][step["selected_candidate"]].get("generation", 1)) == reopened["generation"]]


def _verify_lineage_counters(m, root, run_dir, state, ledger, recover_counters, check_originals):
    calls = ledger.get("calls", [])
    total = ledger.get("total_invocations")
    costs = ledger.get("lineage_invocations", {})
    if (type(total) is not int or total != len(calls)
            or [row.get("number") for row in calls] != list(range(1, total + 1))
            or set(costs) != set(m.candidate_labels(state))
            or any(type(costs[label]) is not int or costs[label] != sum(
                row.get("candidate") == label for row in calls) or not 0 <= costs[label] <= 64
                for label in m.candidate_labels(state))):
        raise ValueError("capability_selection_invocation_accounting_changed")
    if "mvg.run_invocation_limit_source" in state:
        if total > state["mvg.run_invocation_limit"]:
            raise ValueError("capability_selection_run_budget_changed")
        for row in calls:
            if (row.get("reservation_id") != state["run_id"] + ":dispatch:" + str(row["number"])
                    or row.get("run_id") != state["run_id"] or not row.get("reserved_at_utc")
                    or not isinstance(row.get("request_identity"), dict)
                    or type(row.get("generation", 1)) is not int
                    or not 1 <= row.get("generation", 1) <= m.generation(state)
                    or row.get("lineage") != (f"{row['candidate']}-r{row.get('generation', 1)}" if row.get("candidate") else None)):
                raise ValueError("capability_selection_reservation_identity_changed")
    from _mvg_capability_generation import verify_dispatch_receipts
    if m._selector_recovery_active(state):
        from _b_route_selector_recovery import verify_retained_dispatches
        verify_retained_dispatches(root, run_dir, state)
    else:
        verify_dispatch_receipts(run_dir, calls, state=state, check_originals=check_originals)
    from _b_route_planning_runtime import enabled, verify_reservations
    if enabled(state):
        verify_reservations(run_dir, state)
    for attempt in range(1, m.generation(state) + 1):
      for label in m.candidate_labels(state):
        if not check_originals:
            continue  # Live lineage counters may include later committed scopes.
        charged = [row for row in calls if row.get("candidate") == label and row.get("generation", 1) == attempt]
        counter_path = m.candidate_root(run_dir, label, attempt) / "lineage-execution.json"
        if counter_path.is_file():
            counter = m.load_json(counter_path, {})
            count = counter.get("model_invocation_count")
            if (type(count) is not int or count > len(charged)
                    or counter.get("candidate") != label or counter.get("lineage") != f"{label}-r{attempt}"):
                raise ValueError("capability_selection_lineage_budget_changed")
            if "mvg.run_invocation_limit_source" in state and counter.get("reservation_ids") != [
                    row["reservation_id"] for row in charged][:count]:
                raise ValueError("capability_selection_lineage_reservations_changed")
            if count < len(charged):
                if not recover_counters:
                    raise ValueError("capability_selection_historical_counter_incomplete")
                m.atomic_json(counter_path, {"candidate": label, "lineage": f"{label}-r{attempt}",
                    "model_invocation_count": len(charged), "recovered_reserved_invocations": len(charged) - count,
                    "reservation_ids": [row.get("reservation_id") for row in charged]})
        elif charged:
            if not recover_counters:
                raise ValueError("capability_selection_historical_counter_missing")
            m.atomic_json(counter_path, {"candidate": label, "lineage": f"{label}-r{attempt}",
                "model_invocation_count": len(charged), "recovered_reserved_invocations": len(charged),
                "reservation_ids": [row.get("reservation_id") for row in charged]})
    return calls


def _verify_current_prefix(m, root, run_dir, state, ledger, scopes, selected, accepted, records, calls,
                           recover_counters, check_originals):
    current = ledger.get("current")
    if current is not None and (len(selected) >= len(scopes)
            or current.get("order_index") != len(selected)
            or current.get("capability_id") != scopes[len(selected)]["capability_id"]
            or current.get("base_sha256") != m.canonical_sha(accepted)):
        raise ValueError("capability_selection_current_scope_changed")
    if current is not None:
        execution = current.get("execution", 1)
        if type(execution) is not int or execution < 1:
            raise ValueError("capability_selection_current_execution_invalid")
        for label in m.candidate_labels(state):
            local_path = m.scope_workspace(run_dir, label, len(selected), m.generation(state), execution) / "capability-append/append-ledger.json"
            local = m.load_json(local_path, None)
            if local is None:
                continue
            charged = [row for row in calls if row.get("candidate") == label
                       and row.get("capability_id") == current["capability_id"]
                       and row.get("generation", 1) == m.generation(state)
                       and row.get("execution", 1) == execution]
            count = local.get("total_invocations")
            if type(count) is not int or count > len(charged):
                raise ValueError("capability_selection_worker_budget_changed")
            if "mvg.run_invocation_limit_source" in state and [row.get("reservation_id") for row in local.get("calls", [])] != [
                    row["reservation_id"] for row in charged[:count]]:
                raise ValueError("capability_selection_worker_reservations_changed")
            if count < len(charged):
                if not recover_counters:
                    raise ValueError("capability_selection_historical_worker_incomplete")
                if local.get("status") == "admitted" or local.get("records"):
                    raise ValueError("capability_selection_admitted_worker_budget_changed")
                # The host reservation precedes the worker journal. Recover its
                # consumed slots while retaining issue attempts and accepted
                # state, so interruptions never refund a repair opportunity.
                local.setdefault("interrupted_reservations", []).append({"from": count,
                    "through": len(charged), "calls": m.deepcopy(charged[count:])})
                local["total_invocations"] = len(charged)
                pending = local.get("current") or {}
                for row in charged[count:]:
                    local.setdefault("calls", []).append({"number": len(local.get("calls", [])) + 1,
                        "phase": row["phase"], "capability_id": current["capability_id"],
                        "context": pending.get("context", 1), "interrupted": True,
                        "reservation_id": row.get("reservation_id")})
                m.atomic_json(local_path, local)
    if current is not None and current.get("input_sha256") is not None:
        aliases = current.get("aliases") or {}
        if (set(aliases) != set(m.alias_keys(state))
                or set(aliases.values()) != set(m.candidate_labels(state))
                or set(current.get("admissions", {})) != set(m.candidate_labels(state))):
            raise ValueError("capability_selection_current_candidates_changed")
        identity = m.selection_identity(state, scopes[len(selected)], len(selected), accepted,
                                      current["admissions"], aliases)
        if current.get("input_identity") != identity or current["input_sha256"] != m.canonical_sha(identity):
            raise ValueError("capability_selection_current_input_changed")
        for attempt in current.get("selection_attempts", []):
            if attempt.get("status") == "completed":
                m._selected_step(root, run_dir, state, scopes, len(selected), accepted, records, attempt,
                    check_originals=check_originals)
