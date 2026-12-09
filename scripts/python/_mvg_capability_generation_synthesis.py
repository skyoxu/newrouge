"""Reduce inspected evidence and validate the repair boundary."""

from __future__ import annotations



def _compact_task_views(m, rows):
    """Encode repeated task-view fields once while preserving each exact source row."""
    groups = {}
    order = []
    for ordinal, row in enumerate(rows):
        task_id = row.get("taskmaster_id")
        key = ("task", m.canonical_sha(task_id)) if task_id is not None else ("row", str(ordinal))
        if key not in groups:
            groups[key] = {"taskmaster_id": task_id, "views": []}
            order.append(key)
        groups[key]["views"].append({
            "source": row.get("_source_view", "unknown"),
            "fields": {name: value for name, value in row.items()
                       if name not in {"taskmaster_id", "_source_view"}},
        })
    result = []
    for key in order:
        group = groups[key]
        view_rows = [row["fields"] for row in group["views"]]
        shared_keys = set(view_rows[0]) if view_rows else set()
        for row in view_rows[1:]:
            shared_keys = {name for name in shared_keys if name in row and row[name] == view_rows[0][name]}
        group["shared"] = {name: view_rows[0][name] for name in sorted(shared_keys)} if view_rows else {}
        for view, row in zip(group["views"], view_rows):
            view["fields"] = {name: value for name, value in row.items() if name not in shared_keys}
        result.append(group)
    return result


def synthesis_context(m, payload, transport):
    """Build a compact model view while retaining complete source text in transport."""
    reduced = m.deepcopy(payload)
    reduced["evidence"] = m.deepcopy(transport["plan"]["inventory"])
    from _mvg_inspection_scope import SCOPED_SCHEMAS
    if payload.get("evidence_scope_schema") not in SCOPED_SCHEMAS:
        # Preserve historical synthesis hashes. New contexts use the existing
        # typed, ordered lossless codec rather than a second grouping format.
        reduced["task_views"] = m._compact_task_views(reduced.get("task_views", []))
    # Exact source refs remain in the task views and evidence inventory. The
    # repository-wide names-only index remains in transport for local checks.
    reduced.pop("available_reference_paths", None)
    inspections = []
    for record in transport["audits"]:
        audit = m.deepcopy(record["audit"])
        for row in audit.get("reports", {}).values():
            row.pop("citation_texts", None)
        inspections.append(audit)
    reduced["evidence_inspections"] = inspections
    reduced["evidence_context_sha256"] = transport["plan"]["context_sha256"]
    return m.model_context(reduced)


def machine_validation_issues(m, validation, scope, proposal):
    """Attach deterministic object addresses without parsing reviewer prose."""
    requirements = set(scope["cumulative_requirement_ids"])
    flows = proposal["manifest_candidate"].get("flows", [])
    tests = proposal.get("tests", [])
    issues = []
    def named(identifier, code):
        return bool(m.re.search(r"(?<![A-Za-z0-9_-])" + m.re.escape(str(identifier)) + r"(?![A-Za-z0-9_-])", code))
    for code in dict.fromkeys(validation["errors"] + validation["formal_blockers"]):
        detail = {"requirement_ids": sorted(rid for rid in requirements if named(rid, code)),
                  "flow_ids": sorted(row["id"] for row in flows if named(row["id"], code)),
                  "test_ids": sorted(row["id"] for row in tests if named(row["id"], code))}
        if code == "coverage_table_missing_or_empty":
            detail["requirement_ids"] = list(scope["new_requirement_ids"])
        if code == "entrypoints_missing_or_empty":
            routed = {row.get("flow_id") for row in proposal.get("coverage_table", [])
                      if row.get("requirement_id") in requirements}
            detail["flow_ids"] = sorted(row["id"] for row in flows if row.get("handoffs")
                and (set(row.get("requirement_ids", [])) & requirements or row["id"] in routed))
        if "entrypoint" in code:
            for row in proposal.get("entrypoints", []):
                address = str(row.get("path") or row.get("owner_task") or "")
                if address and code.endswith(":" + address):
                    detail["flow_ids"] = sorted(set(detail["flow_ids"]) | set(row.get("flow_ids", [])))
        issues.append({"code": code, "path": "proposal", "detail": detail})
    return issues


def repair_scope_errors(m, old, new, issue, scope=None):
    """Preserve valid increment rows outside the named repair dependency domain."""
    target_requirements, target_flows, target_tests, flows, new_flows, named = _repair_targets(m, old, new, issue, scope)
    errors = []
    if not target_requirements and not target_flows and not target_tests:
        errors.append("repair_target_unresolved")
    for field, project in ((m.VERIFICATION, m.verification_rows), (m.EVIDENCE, m.evidence_rows)):
        old_rows, new_rows = project(old), project(new)
        for row in old_rows:
            if row.get('requirement_id') not in target_requirements and row not in new_rows:
                errors.append('repair_unrelated_' + field + '_changed:' + str(row.get('requirement_id')))
        for row in new_rows:
            if row.get('requirement_id') not in target_requirements and row not in old_rows:
                errors.append('repair_unrelated_' + field + '_added:' + str(row.get('requirement_id')))
    for row in old.get("coverage_table", []):
        if row["requirement_id"] not in target_requirements and row not in new.get("coverage_table", []):
            errors.append("repair_unrelated_coverage_changed:" + row["requirement_id"])
    old_routes, new_routes = m.memberships(old), m.memberships(new)
    if not isinstance(new_routes, list):
        new_routes = []
    route_targets = {fid for fid in set(flows) | set(new_flows) if named(fid)} or target_flows
    for row in old_routes:
        if not (row["requirement_id"] in target_requirements and row["flow_id"] in route_targets) and row not in new_routes:
            errors.append(f"repair_unrelated_requirement_route_changed:{row['requirement_id']}:{row['flow_id']}")
    for row in new_routes:
        if row not in old_routes and not (row["requirement_id"] in target_requirements and row["flow_id"] in route_targets):
            errors.append(f"repair_unrelated_requirement_route_added:{row['requirement_id']}:{row['flow_id']}")
    for fid, row in flows.items():
        if fid not in target_flows and row != new_flows.get(fid):
            errors.append("repair_unrelated_flow_changed:" + fid)
    for row in old.get("tests", []):
        if row["id"] not in target_tests and row not in new.get("tests", []):
            errors.append("repair_unrelated_test_changed:" + row["id"])
    old_tests = {row["id"] for row in old.get("tests", [])}
    for row in new.get("tests", []):
        if row["id"] not in old_tests and row.get("flow_id") not in target_flows:
            errors.append("repair_unrelated_test_added:" + row["id"])
    old_entrypoints = old.get("entrypoints", [])
    for row in old_entrypoints:
        if not set(row.get("flow_ids", [])) & target_flows and row not in new.get("entrypoints", []):
            errors.append("repair_unrelated_entrypoint_changed:" + str(row.get("path", "")))
    for row in new.get("entrypoints", []):
        if row in old_entrypoints:
            continue
        matching = next((prior for prior in old_entrypoints if all(prior.get(field) == row.get(field)
            for field in ("owner_task", "path", "symbol"))), None)
        linked = set(row.get("flow_ids", []))
        if matching is None:
            if not linked or not linked <= target_flows:
                errors.append("repair_unrelated_entrypoint_added:" + str(row.get("path", "")))
        elif linked - set(matching.get("flow_ids", [])) - target_flows:
            errors.append("repair_unrelated_entrypoint_changed:" + str(row.get("path", "")))
    if m.canonical_sha(old) == m.canonical_sha(new):
        errors.append("repair_target_unchanged")
    return errors


def _repair_targets(m, old, new, issue, scope):
    identifiers = [str(issue.get("code", "")), str(issue.get("path", ""))]
    def object_targets(value):
        if isinstance(value, dict):
            for field, body in value.items():
                if field in {"flow_id", "flow_ids", "test_id", "test_ids", "requirement_id", "requirement_ids", "target_flow_id", "source_flow_id"}:
                    identifiers.append(str(body))
                elif field in {"errors", "issues", "detail", "objects"} and isinstance(body, (dict, list)):
                    object_targets(body)
        elif isinstance(value, list):
            for body in value:
                object_targets(body)
    object_targets(issue)
    if issue.get("code") == "append_cumulative_delta_invalid" and isinstance(issue.get("detail"), str):
        # Only deterministic delta diagnostics may carry machine object
        # addresses in text. Reviewer rationale/findings never widen scope.
        identifiers.append(issue["detail"])
    detail = " ".join(identifiers)
    requirements = {row["requirement_id"] for row in old.get("coverage_table", [])}
    requirements |= set((scope or {}).get("cumulative_requirement_ids", []))
    flows = {row["id"]: row for row in old["manifest_candidate"].get("flows", [])}
    def named(identifier):
        return bool(m.re.search(r"(?<![A-Za-z0-9_-])" + m.re.escape(identifier) + r"(?![A-Za-z0-9_-])", detail))
    target_requirements = {rid for rid in requirements if named(rid)}
    target_flows = {fid for fid in flows if named(fid)}
    target_flows |= {fid for fid, row in flows.items() if set(row.get("requirement_ids", [])) & target_requirements}
    target_flows |= {row["flow_id"] for row in old.get("coverage_table", [])
                    if row["requirement_id"] in target_requirements and row.get("flow_id") in flows}
    new_flows = {row["id"]: row for row in new["manifest_candidate"].get("flows", [])}
    if issue.get("repair_action") == "reassign_route" or target_requirements - {
            row["requirement_id"] for row in old.get("coverage_table", [])}:
        target_flows |= {str(row.get("flow_id")) for proposal in (old, new)
                        for row in proposal.get("coverage_table", []) if row["requirement_id"] in target_requirements
                        and row.get("flow_id")}
        target_flows |= {fid for fid, row in new_flows.items()
                         if set(row.get("requirement_ids", [])) & target_requirements}
    target_tests = {row["id"] for row in old.get("tests", []) if named(row["id"])}
    target_flows |= {fid for fid, row in flows.items() if set(row.get("test_ids", [])) & target_tests}
    target_tests |= {tid for fid in target_flows for table in (flows, new_flows)
                    for tid in table.get(fid, {}).get("test_ids", [])}
    if not target_requirements and target_flows:
        target_requirements = {rid for fid in target_flows for rid in flows.get(fid, {}).get("requirement_ids", [])}
    return target_requirements, target_flows, target_tests, flows, new_flows, named
