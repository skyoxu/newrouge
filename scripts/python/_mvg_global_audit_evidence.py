"""Resolve and verify source evidence and immutable audit reports."""


def _nonempty(m, value):
    return isinstance(value, str) and bool(value.strip())


def _artifact(m, run_dir, path, digest):
    target = m.repo_path(run_dir, str(path))
    if (not target.is_relative_to(run_dir.resolve()) or not digest or not target.is_file()
            or m.file_sha(target) != digest):
        raise ValueError("global_audit_artifact_changed:" + str(path))
    return target


def _immutable(m, path, value):
    if path.exists():
        if m.load_json(path, None) != value:
            raise ValueError("global_audit_immutable_artifact_changed:" + str(path))
    else:
        m.atomic_json(path, value)


def _flows(m, proposal, projection):
    if projection is not None:
        return projection["flows"]
    if proposal.get("schema_version") == "newrouge.b-route-read-only-seed.v1":
        return []
    if proposal.get("schema_version") == "newrouge.b-route-planning-candidate.v1":
        return proposal["content"]["definitions"]["flows"]
    return proposal.get("manifest_candidate", {}).get("flows", [])


def _step_flows(m, step, projection):
    delta = step.get("record", {}).get("delta", {})
    if "candidate" in delta:
        return m._flows(delta["candidate"], projection)
    return delta.get("flows", [])


def _verification(m, proposal):
    if proposal.get("schema_version") == "newrouge.b-route-planning-candidate.v1":
        return proposal["content"]["requirement_verification"]
    return m.verification_rows(proposal)


def _scope_entities(m, scope, kind):
    result = set(scope["scope"]["ids"]) if scope["scope"]["kind"] == kind else set()
    result.update(row["id"] for row in scope["closure"]["entities"] if row["kind"] == kind)
    return result


def _audit_projection(m, root, run_dir, proposal):
    """Action-local view of an already verified prefix; never scan catalogs."""
    planned = {"tests": [row["id"] for row in proposal.get("manifest_candidate", {}).get("tests", [])
                          if row.get("state") == "planned"],
        "entrypoints": [row.get("path") for row in proposal.get("entrypoints", []) if row.get("status") == "planned"],
        "manual": m.deepcopy(proposal.get("manual_obligations", []))}
    flows = m._flows(proposal)
    if proposal.get("schema_version") == "newrouge.b-route-planning-candidate.v1":
        import _b_route_candidate as candidate
        # verified_prefix has authenticated this complete local envelope against
        # the run descriptor. The existing owner reads only its frozen bytes and
        # explicitly selected PlanRefs, never unselected catalog/history entries.
        frozen = m.load_json(run_dir / "analysis-input/b-route-prepared.json")
        store = candidate.frozen_bytes(root, frozen["resume_ref"], frozen, candidate.sources.Observations(root))
        owners, _resolve, _plans = candidate.check_owners(proposal["content"], store)
        flows = [definition for (kind, _id), (_owner, definition) in owners.items() if kind == "flow"]
        planned["implementation_objects"] = m.deepcopy([row for row in proposal["content"]["implementation_objects"]
                                                     if row["availability"] == "planned"])
    return {"flows": flows, "planned_obligations": planned}


def _affected_units(m, state, affected, flow_ids, projection):
    result = set(affected)
    if state.get("input_stage") != "3b":
        return result
    for step in state["capability_selection"]["selected"]:
        scope = step["record"]["scope"]
        if (scope.get("unit_kind") == "governed_planning_closure" and
                (m._scope_entities(scope, "capability") & result or m._scope_entities(scope, "flow") & set(flow_ids)
                 or {row["id"] for row in m._step_flows(step, projection)} & set(flow_ids))):
            result.add(scope["capability_id"])
    return set(state["capability_selection"]["order"]) & result


def chain_identity(m, run_dir, state):
    ledger = state["capability_selection"]
    prepared_index = "b-route-prepared.json" if state.get("input_stage") == "3b" else "analysis-index.json"
    return {"run_id": state["run_id"], "analysis_identity_sha256": state["analysis_identity_sha256"],
        "prepared_index_sha256": m.file_sha(run_dir / "analysis-input" / prepared_index),
        "checkpoint_head": m.deepcopy(ledger.get("checkpoint_head")),
        "selected_sha256": m.canonical_sha(ledger["selected"]),
        "proposal_sha256": ledger["accepted_sha256"], "generation": ledger.get("generation", 1),
        "budget": {"total_invocations": ledger["total_invocations"],
            "calls_sha256": m.canonical_sha(ledger.get("calls", [])),
            "lineage_invocations": m.deepcopy(ledger["lineage_invocations"]),
            "limit": state.get("mvg.run_invocation_limit", 192),
            "limit_source": m.deepcopy(state.get("mvg.run_invocation_limit_source"))}}


def _source(m, run_dir, reference, state):
    if (not isinstance(reference, dict) or not m._nonempty(reference.get("path"))
            or not m._nonempty(reference.get("sha256"))):
        raise ValueError("global_conflict_source_identity_invalid")
    ref = reference["path"]
    m.source_path(ref)
    b_prepared = run_dir / "analysis-input/b-route-prepared.json"
    if (state or {}).get("input_stage") == "3b":
        import base64
        from _b_route_codec import raw_digest
        inputs = m.load_json(b_prepared)["inputs"]
        allowed = ref in inputs["closure"]["source_paths"]
        declared_documents = []
        for family in ("constraints", "contexts"):
            declarations = [row for row in inputs["contract"][family] if row["path"] == ref]
            if not declarations:
                continue
            documents = [row for row in inputs[family] if row["path"] == ref
                and declarations[0].keys() <= row.keys()
                and m.canonical_sha({key: row[key] for key in declarations[0]}) == m.canonical_sha(declarations[0])]
            if len(declarations) != 1 or len(documents) != 1:
                raise ValueError("global_conflict_source_not_frozen:" + ref)
            document = documents[0]
            if document.get("absence") is None and "text" in document:
                # Present, explicitly declared documents are full applicable
                # planning inputs in the existing contract, outside 3A closure.
                # No arbitrary evidence path acquires a new source owner.
                allowed = True
                declared_documents.append(document)
        rows = [row for row in inputs["evidence"] if row["path"] == ref and allowed]
        if len(rows) != 1:
            raise ValueError("global_conflict_source_not_frozen:" + ref)
        text = rows[0]["text"]
        raw = text.encode("utf-8")
        if raw_digest(raw) != rows[0]["sha256"] or rows[0]["sha256"] != reference["sha256"]:
            raise ValueError("global_conflict_source_not_frozen:" + ref)
        for declared_document in declared_documents:
            if (not isinstance(declared_document.get("raw_base64"), str)
                    or base64.b64decode(declared_document["raw_base64"], validate=True) != raw
                    or declared_document.get("raw_digest") != reference["sha256"]):
                raise ValueError("global_conflict_source_not_frozen:" + ref)
        citations = reference.get("citations")
        if (not isinstance(citations, list) or not citations
                or any(not isinstance(row, dict) or set(row) != {"line", "text"}
                       or type(row.get("line")) is not int or row["line"] < 1
                       or not isinstance(row["text"], str) for row in citations)):
            raise ValueError("global_conflict_citations_missing:" + ref)
        resolved = m.resolve_citations({"text": text}, {"citations": [row["line"] for row in citations]})
        if resolved != citations or len({row["line"] for row in citations}) != len(citations):
            raise ValueError("global_conflict_citations_changed:" + ref)
        return
    index = m.load_json(run_dir / "analysis-input/analysis-index.json", {})
    prepared = run_dir / "analysis-input"
    copies = [prepared / key for key in index.get("files", {})
              if key in {"sources/" + ref, "references/" + ref}]
    if not copies or ref not in index.get("authority_inputs", {}):
        raise ValueError("global_conflict_source_not_frozen:" + ref)
    for copy in copies:
        if (not copy.is_file() or m.file_sha(copy) != reference["sha256"]
                or m.file_sha(copy) != index["files"][copy.relative_to(prepared).as_posix()]):
            raise ValueError("global_conflict_source_changed:" + ref)
    text = copies[0].read_bytes().decode("utf-8-sig")
    citations = reference.get("citations")
    if (not isinstance(citations, list) or not citations
            or any(not isinstance(row, dict) or set(row) != {"line", "text"}
                   or type(row.get("line")) is not int or row["line"] < 1
                   or not isinstance(row["text"], str) for row in citations)):
        raise ValueError("global_conflict_citations_missing:" + ref)
    resolved = m.resolve_citations({"text": text}, {"citations": [row["line"] for row in citations]})
    if resolved != citations or len({row["line"] for row in citations}) != len(citations):
        raise ValueError("global_conflict_citations_changed:" + ref)


def validate_report(m, run_dir, state, scopes, proposal, report, *, projection):
    """An explicit reviewed declaration supplies semantics; hashes prove its scope."""
    if (not isinstance(report, dict) or report.get("schema_version") != m.REPORT_SCHEMA
            or report.get("run_id") != state["run_id"]
            or report.get("analysis_identity_sha256") != state["analysis_identity_sha256"]
            or report.get("checkpoint_head_sha256") != m.canonical_sha(state["capability_selection"].get("checkpoint_head"))
            or report.get("proposal_sha256") != m.canonical_sha(proposal)
            or report.get("status") != "reviewed" or not m._nonempty(report.get("reviewer"))
            or not m._nonempty(report.get("rationale"))
            or not isinstance(report.get("conflicts"), list) or not report["conflicts"]):
        raise ValueError("global_conflict_declaration_identity_invalid")
    caps = {scope["capability_id"] for scope in scopes}
    caps.update(cid for scope in scopes if scope.get("unit_kind") == "governed_planning_closure"
                for cid in m._scope_entities(scope, "capability"))
    flows = {flow["id"]: flow for flow in m._flows(proposal, projection)}
    flows.update({fid: None for scope in scopes if scope.get("unit_kind") == "governed_planning_closure"
                  for fid in m._scope_entities(scope, "flow")})
    seen = set()
    for issue in report["conflicts"]:
        if (not isinstance(issue, dict) or not isinstance(issue.get("id"), str) or not issue["id"].strip()
                or issue["id"] in seen or issue.get("kind") != "source_conflict"
                or issue.get("severity") != "hard" or not m._nonempty(issue.get("contradiction"))
                or not isinstance(issue.get("capability_ids"), list)
                or not isinstance(issue.get("flow_ids"), list)
                or any(not m._nonempty(value) for value in issue["capability_ids"] + issue["flow_ids"])
                or not (issue["capability_ids"] or issue["flow_ids"])
                or not set(issue["capability_ids"]) <= caps or not set(issue["flow_ids"]) <= flows.keys()
                or not isinstance(issue.get("source_refs"), list) or not issue["source_refs"]):
            raise ValueError("global_conflict_issue_invalid")
        seen.add(issue["id"])
        for ref in issue["source_refs"]:
            if not isinstance(ref, dict) or set(ref) != {"path", "sha256", "citations"}:
                raise ValueError("global_conflict_source_identity_invalid")
            m._source(run_dir, ref, state)
    return m.deepcopy(report["conflicts"])
