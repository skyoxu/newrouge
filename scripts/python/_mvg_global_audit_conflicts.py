"""Audit source conflicts and verify closure."""

from pathlib import Path


def audit(m, root, run_dir, state, *, conflict_report, conflict_report_sha256):
    from _mvg_capability_selection import verified_prefix, verify_published_chain
    scopes, proposal, records = verified_prefix(root, run_dir, state)
    complete = len(records) == len(scopes)
    if complete:
        verify_published_chain(root, run_dir, state)
    projection = m._audit_projection(root, run_dir, proposal)
    report_pointer = state.get("global_conflict_report")
    if conflict_report is not None:
        path = Path(conflict_report).resolve()
        if (not path.is_relative_to((root / "logs").resolve()) or not conflict_report_sha256
                or not path.is_file() or m.file_sha(path) != conflict_report_sha256):
            raise ValueError("global_conflict_report_hash_or_location_invalid")
        report = m.load_json(path, None)
        frozen = run_dir / "global-audits" / "reports" / (m.canonical_sha(report)[7:] + ".json")
        m._immutable(frozen, report)
        report_pointer = {"path": frozen.relative_to(run_dir).as_posix(), "sha256": m.file_sha(frozen)}
    conflicts, gaps = [], []
    if report_pointer:
        try:
            report = m.load_json(m._artifact(run_dir, report_pointer["path"], report_pointer["sha256"]), None)
            conflicts = m.validate_report(run_dir, state, scopes, proposal, report, projection=projection)
        except (OSError, ValueError, KeyError, TypeError, UnicodeError) as exc:
            gaps.append({"code": "conflict_evidence_gap", "reason": str(exc)})
    gaps.extend({"code": "requirement_source_gap", "requirement_id": row.get("requirement_id")}
                for row in m._verification(proposal) if row.get("disposition") == "source_gap")
    if not complete:
        gaps.append({"code": "selected_chain_incomplete"})
    resolved, unresolved = m._reopen_resolutions(run_dir, state)
    gaps.extend({"code": "unresolved_reopened_conflicts", **row} for row in unresolved)
    receipt = {"schema_version": m.AUDIT_SCHEMA, "binding": m.chain_identity(run_dir, state),
        "status": "blocked" if conflicts or gaps else "passed", "complete_chain": complete,
        "conflict_report": m.deepcopy(report_pointer), "hard_conflicts": conflicts, "evidence_gaps": gaps,
        "resolved_reopened_conflicts": resolved,
        "ordinary_overlaps": m._overlaps(proposal, projection),
        "passed_checks": ["selected_prefix", "frozen_sources", "invocation_accounting"],
        "planned_obligations": projection["planned_obligations"],
        "runtime_verified": False,
        "claim": "No reported hard conflicts in the checked evidence; no natural-language contradiction inference."}
    path = run_dir / "global-audits" / (m.canonical_sha(receipt)[7:] + ".json")
    m._immutable(path, receipt)
    state["global_audit"] = {"path": path.relative_to(run_dir).as_posix(), "sha256": m.file_sha(path)}
    if report_pointer:
        state["global_conflict_report"] = report_pointer
    m.atomic_json(run_dir / "run.json", state)
    return {**state["global_audit"], **receipt}


def verified_audit(m, root, run_dir, state, path, digest, *, prefix, projection):
    from _mvg_capability_selection import verified_prefix
    scopes, proposal, records = prefix if prefix is not None else verified_prefix(root, run_dir, state)
    projection = m._audit_projection(root, run_dir, proposal) if projection is None else projection
    pointer = state.get("global_audit") or {}
    if path is not None and (pointer.get("path") != path or pointer.get("sha256") != digest):
        raise ValueError("global_audit_pointer_changed")
    receipt = m.load_json(m._artifact(run_dir, pointer.get("path", ""), pointer.get("sha256")), {})
    if receipt.get("schema_version") != m.AUDIT_SCHEMA or receipt.get("binding") != m.chain_identity(run_dir, state):
        raise ValueError("global_audit_binding_changed")
    report_pointer = receipt.get("conflict_report")
    if report_pointer != state.get("global_conflict_report"):
        raise ValueError("global_audit_report_pointer_changed")
    conflicts = []
    if report_pointer:
        report = m.load_json(m._artifact(run_dir, report_pointer["path"], report_pointer["sha256"]), None)
        conflicts = m.validate_report(run_dir, state, scopes, proposal, report, projection=projection)
    if conflicts != receipt.get("hard_conflicts"):
        raise ValueError("global_audit_conflicts_changed")
    if receipt.get("runtime_verified") is not False:
        raise ValueError("global_audit_planned_obligations_changed")
    if (proposal.get("schema_version") == "newrouge.b-route-planning-candidate.v1"
            and receipt.get("planned_obligations") != projection["planned_obligations"]):
        raise ValueError("global_audit_planned_obligations_changed")
    resolved, unresolved = m._reopen_resolutions(run_dir, state)
    recorded_unresolved = [
        row for row in receipt.get("evidence_gaps", [])
        if isinstance(row, dict) and row.get("code") == "unresolved_reopened_conflicts"
    ]
    expected_unresolved = [{"code": "unresolved_reopened_conflicts", **row} for row in unresolved]
    if receipt.get("resolved_reopened_conflicts") != resolved or recorded_unresolved != expected_unresolved:
        raise ValueError("global_audit_reopen_resolutions_changed")
    source_gaps = any(row.get("disposition") == "source_gap" for row in m._verification(proposal))
    blocked = bool(conflicts or source_gaps or unresolved or len(records) != len(scopes) or receipt.get("evidence_gaps"))
    if (receipt.get("status") != ("blocked" if blocked else "passed")
            or receipt.get("complete_chain") is not (len(records) == len(scopes))):
        raise ValueError("global_audit_verdict_changed")
    return receipt


def closure(m, state, proposal, conflicts, *, projection):
    """No deterministic rebase proof exists: invalidate every cumulative successor."""
    ledger = state["capability_selection"]
    affected = {cid for row in conflicts for cid in row["capability_ids"]}
    flows = {fid for row in conflicts for fid in row["flow_ids"]}
    for flow in m._flows(proposal, projection):
        if flow["id"] in flows:
            affected.update(flow.get("capability_refs", flow.get("capability_ids", [])))
    affected = m._affected_units(state, affected, flows, projection)
    # Bind flow changes to the earliest checkpoint that introduced or changed it.
    indices = [index for index, cid in enumerate(ledger["order"][:len(ledger["selected"])]) if cid in affected]
    for index, step in enumerate(ledger["selected"]):
        if any(flow.get("id") in flows for flow in m._step_flows(step, projection)):
            indices.append(index)
    if not indices:
        raise ValueError("reopen_no_accepted_affected_checkpoint")
    start = min(indices)
    return {"earliest_order_index": start, "affected_capability_ids": sorted(affected), "affected_flow_ids": sorted(flows),
        "invalidated_capability_ids": ledger["order"][start:len(ledger["selected"])],
        "invalidated_checkpoints": [m.deepcopy(row["checkpoint"]) for row in ledger["selected"][start:]],
        "replacement_order": ledger["order"][start:]}


def resolution_boundaries(m, state, proposal, conflicts, *, projection):
    order = state["capability_selection"]["order"]
    result = {}
    for issue in conflicts:
        affected = set(issue["capability_ids"])
        for flow in m._flows(proposal, projection):
            if flow["id"] in issue["flow_ids"]:
                affected.update(flow.get("capability_refs", flow.get("capability_ids", [])))
        affected = m._affected_units(state, affected, issue["flow_ids"], projection)
        indices = [order.index(cid) for cid in affected]
        indices.extend(index for index, step in enumerate(state["capability_selection"]["selected"])
            if any(flow.get("id") in issue["flow_ids"] for flow in m._step_flows(step, projection)))
        if not indices:
            raise ValueError("reopen_conflict_resolution_boundary_missing")
        result[issue["id"]] = max(indices)
    return result
