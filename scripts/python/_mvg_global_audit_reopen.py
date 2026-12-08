"""Plan and execute the existing durable reopen procedure."""


def plan_reopen(m, root, run_dir, state, *, audit_path, audit_sha256):
    from _mvg_capability_selection import verified_prefix
    if not m.enabled(state) or (run_dir / "apply-journal.json").exists() or state.get("applied"):
        raise ValueError("reopen_checkpoint_or_apply_journal_blocked")
    prefix = verified_prefix(root, run_dir, state)
    _, proposal, _ = prefix
    projection = m._audit_projection(root, run_dir, proposal)
    receipt = m.verified_audit(root, run_dir, state, audit_path, audit_sha256, prefix=prefix, projection=projection)
    if not receipt.get("hard_conflicts") or receipt.get("evidence_gaps"):
        raise ValueError("reopen_requires_source_backed_hard_conflict")
    plan = {"schema_version": m.PLAN_SCHEMA, "run_id": state["run_id"],
        "binding": m.chain_identity(run_dir, state), "audit": m.deepcopy(state["global_audit"]),
        "conflicts": m.deepcopy(receipt["hard_conflicts"]), **m.closure(state, proposal, receipt["hard_conflicts"], projection=projection),
        "conflict_resolution_boundaries": m.resolution_boundaries(state, proposal, receipt["hard_conflicts"], projection=projection),
        "next_generation": state["capability_selection"].get("generation", 1) + 1,
        "replacement_policy": "three_independently_admitted_candidates_then_comparison_and_atomic_checkpoint",
        "refund_invocations": False}
    path = run_dir / "reopen-plans" / (m.canonical_sha(plan)[7:] + ".json")
    m._immutable(path, plan)
    return {"path": path.relative_to(run_dir).as_posix(), "sha256": m.file_sha(path), **plan}


def _verify_reopen_plan(m, root, run_dir, state, plan, *, historical):
    from _mvg_capability_selection import verified_prefix, verify_published_chain
    if (not m.enabled(state) or (run_dir / "apply-journal.json").exists() or state.get("applied")
            or plan.get("schema_version") != m.PLAN_SCHEMA or plan.get("run_id") != state["run_id"]
            or plan.get("binding") != m.chain_identity(run_dir, state)):
        raise ValueError("reopen_stale_binding_or_apply_journal")
    prefix = verified_prefix(root, run_dir, state, check_originals=not historical)
    scopes, proposal, records = prefix
    projection = m._audit_projection(root, run_dir, proposal)
    receipt = m.verified_audit(root, run_dir, state, plan.get("audit", {}).get("path"),
        plan.get("audit", {}).get("sha256"), prefix=prefix, projection=projection)
    if len(records) == len(scopes):
        verify_published_chain(root, run_dir, state, verified=prefix, check_originals=not historical)
    if (not receipt.get("hard_conflicts") or receipt.get("evidence_gaps")
            or plan.get("conflicts") != receipt["hard_conflicts"]
            or any(plan.get(key) != value for key, value in m.closure(state, proposal, receipt["hard_conflicts"], projection=projection).items())
            or plan.get("conflict_resolution_boundaries") != m.resolution_boundaries(state, proposal, receipt["hard_conflicts"], projection=projection)
            or plan.get("next_generation") != state["capability_selection"].get("generation", 1) + 1
            or plan.get("replacement_policy") != "three_independently_admitted_candidates_then_comparison_and_atomic_checkpoint"
            or plan.get("refund_invocations") is not False):
        raise ValueError("reopen_plan_closure_changed")
    return proposal


def _reopen_projection(m, run_dir, state, plan, plan_path, plan_sha256, proposal):
    start = plan["earliest_order_index"]
    pending = m.deepcopy(state)
    ledger = pending["capability_selection"]
    archive = {"schema_version": "newrouge.mvg-reopen-history.v1", "plan": {"path": plan_path, "sha256": plan_sha256},
        "audit": m.deepcopy(state["global_audit"]), "prior_state": m.deepcopy(state),
        "proposal": proposal, "replacement_order": plan["replacement_order"]}
    archive_path = run_dir / "reopen-history" / (m.canonical_sha(archive)[7:] + ".json")
    m._immutable(archive_path, archive)
    ledger["selected"] = ledger["selected"][:start]
    head = ledger["selected"][-1]["checkpoint"] if start else None
    from _mvg_capability_generation import seed_proposal
    accepted = m.load_checkpoint(run_dir, head)["accepted"] if head else seed_proposal(state, run_dir / "analysis-input")
    ledger.update(checkpoint_head=head, accepted_sha256=m.canonical_sha(accepted), current=None,
                  generation=plan["next_generation"])
    ledger.pop("terminal", None)
    pending.setdefault("reopen_history", []).append({"path": archive_path.relative_to(run_dir).as_posix(),
        "sha256": m.file_sha(archive_path), "plan": {"path": plan_path, "sha256": plan_sha256},
        "replacement_order": plan["replacement_order"], "generation": plan["next_generation"]})
    inherited, boundaries = {}, {}
    for _, context in sorted(pending.get("reopen_contexts", {}).items(), key=lambda kv: int(kv[0])):
        for issue in context["conflicts"]:
            inherited[issue["id"]] = issue
        boundaries.update(context["resolution_boundaries"])
    for issue in plan["conflicts"]:
        if issue["id"] in inherited and inherited[issue["id"]] != issue:
            raise ValueError("reopen_conflict_id_reused_with_different_evidence")
        inherited[issue["id"]] = issue
    boundaries.update(plan["conflict_resolution_boundaries"])
    pending.setdefault("reopen_contexts", {})[str(plan["next_generation"])] = {
        "generation": plan["next_generation"], "plan": {"path": plan_path, "sha256": plan_sha256},
        "conflicts": m.deepcopy(list(inherited.values())), "replacement_order": plan["replacement_order"],
        "resolution_boundaries": boundaries}
    for key in ("global_audit", "global_conflict_report", "selected_admission_review", "selected_candidate",
                "selection_block_reason", "selection_input_candidates", "admitted_candidates"):
        pending.pop(key, None)
    pending.update(phase="reopened", selection_status="pending", candidate_attempts={}, candidate_admissions={})
    revoked = [row["transaction_id"] for row in plan["invalidated_checkpoints"]]
    revoked += [row["adoption"]["source_transaction_id"] for row in state["capability_selection"]["selected"][start:]
                if row.get("kind") == "adoption"]
    return pending, sorted(set(revoked))


def _transaction_path(m, run_dir, plan_path, plan_sha256):
    return run_dir / "reopen-transactions" / (m.canonical_sha({"path": plan_path, "sha256": plan_sha256})[7:] + ".json")


def _transaction_result(m, transaction):
    pending = transaction["pending_state"]
    ledger = pending["capability_selection"]
    return {"status": "reopened", "run_id": pending["run_id"], "generation": ledger["generation"],
        "history": pending["reopen_history"][-1], "replacement_order": transaction["replacement_order"],
        "replacement_selections": [], "total_invocations": ledger["total_invocations"]}


def _commit_marker(m, path, transaction):
    return {"schema_version": "newrouge.mvg-reopen-commit.v1", "transaction_sha256": m.file_sha(path),
        "pending_state_sha256": m.canonical_sha(transaction["pending_state"])}


def assert_no_pending_reopen(m, run_dir):
    for path in (run_dir / "reopen-transactions").glob("*.json"):
        if path.name.endswith(".committed.json"):
            continue
        transaction = m.load_json(path, {})
        if m.load_json(path.with_suffix(".committed.json"), None) != m._commit_marker(path, transaction):
            raise ValueError("pending_reopen_same_plan_recovery_required")


def execute_reopen(m, root, run_dir, state, *, plan_path, plan_sha256, writer):
    """Only an explicit same-plan retry may finish a write-ahead revocation."""
    from _mvg_capability_selection import verified_prefix
    from _mvg_capability_recovery import assert_epoch, revoke
    path = m._transaction_path(run_dir, plan_path, plan_sha256)
    transaction = m.load_json(path, None)
    plan = m.load_json(m._artifact(run_dir, plan_path, plan_sha256), {})
    if transaction is None:
        m.assert_no_pending_reopen(run_dir)
        if m.load_json(run_dir / "run.json", None) != state:
            raise ValueError("reopen_coordinator_state_changed")
        proposal = m._verify_reopen_plan(root, run_dir, state, plan)
        pending, revoked = m._reopen_projection(run_dir, state, plan, plan_path, plan_sha256, proposal)
        verified_prefix(root, run_dir, pending)
        transaction = {"schema_version": "newrouge.mvg-reopen-transaction.v1",
            "plan": {"path": plan_path, "sha256": plan_sha256}, "prior_state": m.deepcopy(state),
            "pending_state": pending, "revoked": revoked, "replacement_order": plan["replacement_order"]}
        m._immutable(path, transaction)
    else:
        prior, pending = transaction["prior_state"], transaction["pending_state"]
        if (transaction.get("schema_version") != "newrouge.mvg-reopen-transaction.v1"
                or transaction.get("plan") != {"path": plan_path, "sha256": plan_sha256}
                or m.load_json(run_dir / "run.json", None) not in (prior, pending)
                or state not in (prior, pending)):
            raise ValueError("reopen_transaction_binding_changed")
        proposal = m._verify_reopen_plan(root, run_dir, prior, plan, historical=True)
        expected, revoked = m._reopen_projection(run_dir, prior, plan, plan_path, plan_sha256, proposal)
        if (pending != expected or transaction.get("revoked") != revoked
                or transaction.get("replacement_order") != plan["replacement_order"]):
            raise ValueError("reopen_transaction_projection_changed")
        # Current authority and retained selections still require the live epoch.
        if prior.get("recovery"):
            assert_epoch(root, prior)
        verified_prefix(root, run_dir, pending)
    prior, pending = transaction["prior_state"], transaction["pending_state"]
    if prior.get("recovery"):
        assert_epoch(root, prior)
    revoke(root, prior, transaction["revoked"])
    try:
        if m.load_json(run_dir / "run.json", None) == prior:
            writer(run_dir / "run.json", pending)
    except BaseException:
        # A failure after replace has committed. A failure before replace has not.
        # Never try to undo or overwrite either observable atomic outcome.
        observed = m.load_json(run_dir / "run.json", None)
        if observed not in (prior, pending):
            raise RuntimeError("reopen_commit_outcome_unknown")
        raise
    verified_prefix(root, run_dir, m.load_json(run_dir / "run.json", {}))
    m._immutable(path.with_suffix(".committed.json"), m._commit_marker(path, transaction))
    state.clear()
    state.update(pending)
    return m._transaction_result(transaction)


def operate(m, root, *, run_id, operation, **kwargs):
    import plan_mvg as pm
    from _mvg_capability_selection import verified_prefix
    from _mvg_capability_recovery import operation_lock, assert_epoch
    run_path = pm._run_dir(root, run_id) / "run.json"
    raw = m.load_json(run_path, {})
    from _b_route_planning_runtime import enabled as b_enabled, descriptor, run_location, validate_input
    is_b = b_enabled(raw)
    if (raw.get("run_id") != run_id or (not is_b and raw.get("schema_version") != pm.RUN_SCHEMA)):
        raise ValueError("reopen_run_identity_invalid")
    run_dir = run_path.parent
    if is_b and run_location(root, descriptor(raw)["planner"], run_id) != run_dir:
        raise ValueError("reopen_run_identity_invalid")
    with operation_lock(root, raw), m.coordinator_lock(run_dir):
        try:
            raw = m.load_json(run_path, {})
            if (raw.get("run_id") != run_id or b_enabled(raw) != is_b
                    or (not is_b and raw.get("schema_version") != pm.RUN_SCHEMA)
                    or (is_b and run_location(root, descriptor(raw)["planner"], run_id) != run_dir)):
                raise ValueError("reopen_run_identity_invalid")
            if raw.get("recovery"):
                assert_epoch(root, raw)
            if (run_dir / "checkpoint-commit-outcome.json").is_file():
                m.recover_commit_outcome(run_dir, raw, verify=lambda: verified_prefix(root, run_dir, raw))
            if operation == "reopen" and m._transaction_path(run_dir, kwargs["plan_path"], kwargs["plan_sha256"]).is_file():
                return m.execute_reopen(root, run_dir, raw, **kwargs)
            if is_b:
                descriptor(raw)
                validate_input(root, run_dir, raw)
                m.assert_no_pending_reopen(run_dir)
                from _mvg_capability_recovery import assert_active_chain
                assert_active_chain(root, raw, run_dir)
                state = raw
            else:
                _, state = pm._load_run(root, run_id)
            m.recover_commit_outcome(run_dir, state, verify=lambda: verified_prefix(root, run_dir, state))
            return {"audit": m.audit, "reopen-plan": m.plan_reopen, "reopen": m.execute_reopen}[operation](
                root, run_dir, state, **kwargs)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, UnicodeError) as exc:
            evidence = {"operation": operation, "run_id": run_id, "reason": str(exc),
                "arguments": {key: value for key, value in kwargs.items() if key != "writer"}}
            m._immutable(run_dir / "global-audit-diagnostics" / (m.canonical_sha(evidence)[7:] + ".json"), evidence)
            if isinstance(exc, (KeyError, TypeError)):
                raise ValueError("global_audit_malformed_artifact:" + type(exc).__name__) from exc
            raise
