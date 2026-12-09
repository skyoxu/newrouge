"""Resolve Capability candidate paths, frozen scopes and receipts."""

from __future__ import annotations

def generation(m, state):
    value = state.get("capability_selection", {}).get("generation", 1)
    if type(value) is not int or value < 1:
        raise ValueError("capability_selection_generation_invalid")
    return value


def candidate_root(m, run_dir, label, attempt):
    root = run_dir / "candidates" / label
    return root if attempt == 1 else root / f"generation-{attempt}"


def scope_workspace(m, run_dir, label, index, attempt, execution=1):
    path = m.candidate_root(run_dir, label, attempt) / f"scope-{index + 1}"
    return path if execution == 1 else path / f"execution-{execution}"


def frozen_scopes(m, state, prepared):
    from _b_route_planning_runtime import enabled, scopes
    if enabled(state):
        return scopes(state, prepared)
    statuses = {str(row["id"]): str(row.get("status", "")).lower()
                for row in m.load_json(prepared / "task-master.json", {}).get("master", {}).get("tasks", [])}
    return m.capability_scopes(m.load_json(prepared / "capabilities.v1.json", {}),
        m.load_json(prepared / "semantic-requirements.v1.json", {}), state.get("planning_scope"), statuses, prepared=prepared)


def _artifact(m, run_dir, relative, expected):
    path = m.repo_path(run_dir, str(relative))
    if not path.is_relative_to(run_dir.resolve()) or not expected or not path.is_file() or m.file_sha(path) != expected:
        raise ValueError("capability_selection_artifact_identity_changed:" + str(relative))
    return path


def candidate_artifacts(m, root, run_dir, state, scopes, index, accepted, prefix, admission, *, check_originals=True):
    """Recheck every selected predecessor and the current admitted increment."""
    if m._selector_recovery_active(state):
        from _b_route_selector_recovery import retained_candidate_artifacts
        return retained_candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix,
                                            admission, check_originals=check_originals)
    import plan_mvg as pm
    from _mvg_planning_review import review_execution_errors
    if admission.get("status") != "admitted":
        raise ValueError("capability_selection_candidate_not_admitted")
    label = str(admission.get("candidate") or "")
    if label not in set(m.candidate_labels(state)):
        raise ValueError("capability_selection_candidate_label_invalid")
    workspace = m.repo_path(run_dir, admission["workspace"])
    attempt = admission.get("generation", 1)
    if type(attempt) is not int or not 1 <= attempt <= m.generation(state):
        raise ValueError("capability_selection_candidate_generation_invalid")
    execution_number = admission.get("execution", 1)
    if type(execution_number) is not int or execution_number < 1:
        raise ValueError("capability_selection_candidate_execution_invalid")
    if workspace != m.scope_workspace(run_dir, label, index, attempt, execution_number).resolve():
        raise ValueError("capability_selection_candidate_workspace_binding_invalid")
    if admission.get("lineage") != f"{label}-r{attempt}":
        raise ValueError("capability_selection_candidate_lineage_invalid")
    pm._validate_input_freshness(root, workspace, state, check_originals=check_originals)
    proposal_path = m._artifact(run_dir, admission["proposal_path"], admission["proposal_sha256"])
    proof_path = m._artifact(run_dir, admission["proof_path"], admission["proof_sha256"])
    execution_path = m._artifact(run_dir, admission["execution_path"], admission["execution_sha256"])
    if any(not path.is_relative_to(workspace) for path in (proposal_path, proof_path, execution_path)):
        raise ValueError("capability_selection_candidate_workspace_changed")
    proposal, proof, execution = (m.load_json(path, {}) for path in (proposal_path, proof_path, execution_path))
    from _mvg_global_audit import reopen_context
    records_list = proof.get("records")
    if not isinstance(records_list, list) or not records_list:
        raise ValueError("capability_selection_candidate_prefix_changed")
    if records_list[-1].get("proof", {}).get("reopen_context") != reopen_context(state, scopes[index], attempt):
        raise ValueError("capability_selection_candidate_reopen_context_changed")
    if (records_list[:-1] != prefix or proof.get("scopes") != scopes[:index + 1]
            or records_list[-1].get("base_sha256") != m.canonical_sha(accepted)):
        raise ValueError("capability_selection_candidate_prefix_changed")
    errors = pm.candidate_admission_errors(root, state, proposal, proof,
        append_requirement_ids=set(scopes[index]["cumulative_requirement_ids"]), check_originals=check_originals)
    errors += review_execution_errors(state, proposal, execution, proof)
    if state.get("input_stage") == "3b":
        from _b_route_planning_runtime import verify_proof_reservations
        verify_proof_reservations(root, state, proof, admission=admission)
    if errors:
        raise ValueError("capability_selection_candidate_proof_invalid:" + str(errors))
    local_ledger = m.load_json(workspace / "capability-append/append-ledger.json", {})
    calls = state["capability_selection"].get("calls", [])
    expected_calls = sum(row.get("candidate") == label and row.get("capability_id") == scopes[index]["capability_id"]
                         and row.get("generation", 1) == attempt
                         and row.get("execution", 1) == execution_number
                         for row in calls)
    if (type(admission.get("total_invocations")) is not int
            or admission["total_invocations"] != execution.get("total_invocations")
            or admission["total_invocations"] != local_ledger.get("total_invocations")
            or admission["total_invocations"] != expected_calls
            or local_ledger.get("records") != proof.get("records", [])[-1:]):
        raise ValueError("capability_selection_candidate_execution_totals_changed")
    return proposal, proof, execution


def selection_identity(m, state, scope, index, base, admissions, aliases):
    return {"schema_version": "newrouge.mvg-capability-selection-input.v1",
        **({"runtime_identity": state["runtime_identity"], "epoch": state.get("recovery", {}).get("epoch")}
            if state.get("input_stage") == "3b" else {}),
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "run_id": state["run_id"], "capability_id": scope["capability_id"],
        "scope_sha256": m.canonical_sha(scope), "order_index": index, "base_sha256": m.canonical_sha(base),
        "candidates": {alias: {key: admissions[label][key] for key in
            ("lineage", "proposal_sha256", "proof_sha256", "execution_sha256")}
            for alias, label in aliases.items()}}
