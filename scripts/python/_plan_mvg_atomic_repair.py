"""Atomic repair scope verification helpers for focused MVG candidate repairs."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from _plan_mvg_runtime import pm


def _resolve_repair_domain(
    base: dict[str, Any],
    changed: dict[str, Any],
    issue: dict[str, Any],
) -> tuple[str, str, set[str], bool, dict[str, dict[str, Any]], set[str]]:
    code = str(issue.get("code") or "")
    rid = str(issue.get("requirement_id") or "")
    flow_id = str(issue.get("flow_id") or "")
    suffix = code.rsplit(":", 1)[-1] if ":" in code else ""
    known_requirements = {str(row.get("requirement_id")) for row in base.get("coverage_table", [])}
    flows = {str(row.get("id")): row for row in base.get("manifest_candidate", {}).get("flows", [])}
    if not rid and suffix in known_requirements:
        rid = suffix
    if not flow_id and suffix in flows:
        flow_id = suffix
    affected_flows = (
        {flow_id}
        if flow_id
        else {key for key, row in flows.items() if rid in row.get("requirement_ids", [])}
    )
    route_change = bool(pm.requirement_route_repair_id(issue)) and bool(rid)
    if route_change:
        revised_rows = changed.get("manifest_candidate", {}).get("flows", [])
        affected_flows.update(
            str(row.get("id")) for row in revised_rows
            if isinstance(row, dict) and rid in row.get("requirement_ids", [])
        )
    if code.startswith("coverage_"):
        affected_flows = set()
    affected_tests = {str(tid) for fid in affected_flows for tid in flows.get(fid, {}).get("test_ids", [])}
    for test in changed.get("tests", []):
        if (
            test.get("flow_id") in affected_flows
            and test.get("state") == "planned"
            and not pm.planned_verification_errors(test, flows.get(str(test.get("flow_id")), {}))
        ):
            affected_tests.add(str(test.get("id")))
    return code, rid, affected_flows, route_change, flows, affected_tests


def _check_affected_flows_and_routes(
    flows: dict[str, dict[str, Any]],
    revised_flows: dict[str, dict[str, Any]],
    affected_flows: set[str],
    affected_tests: set[str],
    code: str,
    rid: str,
    route_change: bool,
) -> list[str]:
    errors: list[str] = []
    for fid in affected_flows:
        old, new = flows.get(fid, {}), revised_flows.get(fid, {})
        protected = ("id", "task_ids", "source_paths", "test_ids")
        if not route_change:
            protected += ("requirement_ids", "capability_refs")
        for field in protected:
            if field == "test_ids" and set(old.get(field, [])) <= set(new.get(field, [])) <= affected_tests:
                continue
            if old.get(field) != new.get(field):
                errors.append(f"repair_protected_flow_field:{fid}:{field}")
        if route_change:
            if (set(old.get("requirement_ids", [])) ^ set(new.get("requirement_ids", []))) - {rid}:
                errors.append(f"repair_unrelated_flow_requirement_change:{fid}")
        if code.startswith("segment_flow_change_review_missing:") and old != new:
            errors.append(f"repair_review_only_flow_changed:{fid}")
    if route_change and rid:
        old_owners = {fid for fid, row in flows.items() if rid in row.get("requirement_ids", [])}
        new_owners = {fid for fid, row in revised_flows.items() if rid in row.get("requirement_ids", [])}
        if len(new_owners) != 1 or old_owners == new_owners:
            errors.append("repair_requirement_route_not_reassigned")
        for fid in set(flows) | set(revised_flows):
            old, new = flows.get(fid, {}), revised_flows.get(fid, {})
            if fid in old_owners | new_owners:
                if (set(old.get("requirement_ids", [])) ^ set(new.get("requirement_ids", []))) - {rid}:
                    errors.append(f"repair_unrelated_flow_requirement_change:{fid}")
                for field in ("capability_refs", "task_ids", "source_paths", "test_ids", "handoffs"):
                    if old.get(field) != new.get(field):
                        errors.append(f"repair_protected_flow_field:{fid}:{field}")
            elif old != new:
                errors.append(f"repair_unrelated_flow_change:{fid}")
    return errors


def _outside_repair_section(
    key: str,
    row: dict[str, Any],
    rid: str,
    affected_flows: set[str],
    affected_tests: set[str],
) -> bool:
    if key == "coverage_table":
        return str(row.get("requirement_id")) != rid if rid else row.get("flow_id") not in affected_flows
    if key == "entrypoints":
        return not set(row.get("flow_ids", [])).intersection(affected_flows)
    return str(row.get("id")) not in (affected_flows if key == "change_reviews" else affected_tests)


def _check_collateral_fields(
    base: dict[str, Any],
    changed: dict[str, Any],
    rid: str,
    affected_flows: set[str],
    affected_tests: set[str],
) -> list[str]:
    errors: list[str] = []
    for key in set(base) | set(changed):
        if key == "manifest_candidate":
            left, right = deepcopy(base.get(key, {})), deepcopy(changed.get(key, {}))
            for field in ("flows", "tests"):
                allowed = affected_flows if field == "flows" else affected_tests
                left[field] = [row for row in left.get(field, []) if str(row.get("id")) not in allowed]
                right[field] = [row for row in right.get(field, []) if str(row.get("id")) not in allowed]
            if left != right:
                errors.append("repair_unrelated_manifest_change")
        elif key in {"coverage_table", "entrypoints", "tests", "change_reviews"}:
            left_rows = [row for row in base.get(key, []) if _outside_repair_section(key, row, rid, affected_flows, affected_tests)]
            right_rows = [row for row in changed.get(key, []) if _outside_repair_section(key, row, rid, affected_flows, affected_tests)]
            if left_rows != right_rows:
                errors.append(f"repair_unrelated_{key}_change")
        elif base.get(key) != changed.get(key):
            errors.append(f"repair_unrelated_field_change:{key}")
    return errors


def atomic_repair_errors(
    base: dict[str, Any],
    changed: dict[str, Any],
    issue: dict[str, Any],
    base_sha256: str,
) -> list[str]:
    """Reject collateral row/field changes against the exact current proposal."""
    if pm.canonical_sha(base) != base_sha256:
        return ["repair_base_hash_mismatch"]
    code, rid, affected_flows, route_change, flows, affected_tests = _resolve_repair_domain(base, changed, issue)
    if not rid and not affected_flows and not code.startswith("coverage_"):
        return ["repair_dependency_domain_unresolved"] if base != changed else []
    errors: list[str] = []
    old_targets = [row for row in base.get("coverage_table", []) if row.get("requirement_id") == rid]
    new_targets = [row for row in changed.get("coverage_table", []) if row.get("requirement_id") == rid]
    if rid and old_targets and len(new_targets) != 1:
        errors.append("repair_target_row_cardinality_invalid")
    revised_flows = {str(row.get("id")): row for row in changed.get("manifest_candidate", {}).get("flows", [])}
    errors.extend(_check_affected_flows_and_routes(
        flows, revised_flows, affected_flows, affected_tests, code, rid, route_change,
    ))
    errors.extend(_check_collateral_fields(base, changed, rid, affected_flows, affected_tests))
    if code.startswith("routing_reassign:"):
        old_routing, new_routing = issue.get("base_routes"), issue.get("changed_routes")
        if isinstance(old_routing, list) and isinstance(new_routing, list):
            if [row for row in old_routing if row.get("requirement_id") != rid] != [
                row for row in new_routing if row.get("requirement_id") != rid
            ]:
                errors.append("repair_unrelated_route_change")
    return sorted(set(errors))


EXPORTS = ("atomic_repair_errors",)
