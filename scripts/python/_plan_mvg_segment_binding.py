"""Planned verification binding, manifest test IDs, reusable segment loader, and active requirements."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def planned_verification_errors(test: dict[str, Any], flow: dict[str, Any]) -> list[str]:
    """Additive verification must bind to an actual journey and real owner."""
    errors = []
    test_id = str(test.get("id") or "")
    if str(test.get("flow_id") or "") != str(flow.get("id") or ""):
        errors.append("segment_verification_flow_mismatch")
    if test.get("state") != "planned":
        errors.append("segment_verification_not_planned")
    if (type(test.get("owner_task")) is not int
            or test.get("owner_task") not in flow.get("task_ids", [])):
        errors.append("segment_verification_owner_outside_flow")
    requirements = test.get("requirement_ids")
    if (not isinstance(requirements, list) or not requirements
            or not set(requirements).issubset(flow.get("requirement_ids", []))):
        errors.append("segment_verification_requirements_outside_flow")
    indexes = test.get("handoff_indexes")
    if (not isinstance(indexes, list) or not indexes
            or any(type(i) is not int or i < 0 or i >= len(flow.get("handoffs", [])) for i in indexes)):
        errors.append("segment_verification_handoff_outside_flow")
    for field in ("inputs", "assertions", "implementation_acceptance"):
        if not isinstance(test.get(field), str) or not test[field].strip():
            errors.append(f"segment_verification_missing_{field}")
    if not re.fullmatch(re.escape(f"verify-{flow.get('id')}-") + r"[a-z0-9][a-z0-9-]*", test_id):
        errors.append("segment_verification_id_outside_flow")
    return errors


def bind_planned_verification(proposal: dict[str, Any], baseline: dict[str, Any]) -> None:
    """Append model-owned planned tests to their explicit handoffs, retaining regressions."""
    baseline_tests = {str(row.get("id")) for row in baseline.get("tests", [])}
    flows = {str(row.get("id")): row for row in proposal.get("manifest_candidate", {}).get("flows", [])}
    for test in proposal.get("tests", []):
        if str(test.get("id")) in baseline_tests:
            continue
        fid = str(test.get("flow_id") or "")
        flow = flows.get(fid, {})
        errors = pm.planned_verification_errors(test, flow)
        if errors:
            raise pm.MVGSegmentRoutingError(";".join(errors), [{"code": error, "path": "tests"} for error in errors])
        test_id = str(test["id"])
        if test_id not in flow.get("test_ids", []):
            flow.setdefault("test_ids", []).append(test_id)
        for index in test["handoff_indexes"]:
            handoff = flow["handoffs"][index]
            if test_id not in handoff.get("test_ids", []):
                handoff.setdefault("test_ids", []).append(test_id)


def bind_manifest_test_ids(proposal: dict[str, Any], *,
                           preserve_flow_ids: set[str] | None = None) -> None:
    """Bind generated test routes without weakening cumulative baseline flows.

    A cumulative proposal may add newly scoped flows while its test segment only
    routes those new IDs.  Existing baseline flows are intentionally retained
    when they have no route in this round; newly added flows must receive an
    explicit route and otherwise remain invalid for deterministic retry.
    """
    manifest = proposal.get("manifest_candidate")
    if not isinstance(manifest, dict):
        return
    tests = proposal.get("tests")
    if not isinstance(tests, list):
        return
    by_flow: dict[str, list[str]] = {}
    for row in tests:
        if not isinstance(row, dict):
            continue
        test_id = str(row.get("id") or "").strip()
        flow_id = str(row.get("flow_id") or "").strip()
        if test_id and flow_id:
            by_flow.setdefault(flow_id, []).append(test_id)
    preserved = {str(value) for value in (preserve_flow_ids or set())}
    for flow in manifest.get("flows", []):
        if not isinstance(flow, dict):
            continue
        flow_id = str(flow.get("id") or "")
        routed = list(dict.fromkeys(by_flow.get(flow_id, [])))
        if flow_id in preserved:
            # Existing cumulative flows already have evidence-bound test
            # routes. A generated test segment must not replace each narrow
            # handoff binding with the entire flow's test inventory.
            continue
        test_ids = routed
        flow["test_ids"] = test_ids
        for handoff in flow.get("handoffs", []):
            if isinstance(handoff, dict):
                handoff["test_ids"] = list(test_ids)


def load_reusable_segment(run_dir: Path, *, current_attempt: int, index: int,
                          section: str, identity: str, scope_id: str,
                          prepared: Path | None = None,
                          available_source_paths: list[str] | None = None,
                          available_contract_paths: list[str] | None = None,
                          available_test_paths: list[str] | None = None,
                          routing_request: dict[str, Any] | None = None,
                          flow_context: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """Load only a prior segment whose route and payload envelope are valid."""
    payload_key = {"flows": "flows", "coverage": "coverage_table",
                   "entrypoints": "entrypoints", "tests": "tests"}.get(section)
    if payload_key is None:
        return None
    for prior_attempt in range(current_attempt - 1, 0, -1):
        acceptance = pm.load_json(run_dir / f"proposal-attempt-{prior_attempt}-acceptance.json", {})
        if acceptance.get("status") == "rejected":
            continue
        path = (run_dir / "model-workspace" / f"attempt-{prior_attempt}" / "llm-sandbox"
                / f"attempt-{prior_attempt}" / f"segments-{index:03d}-{section}"
                / f"{index:03d}-{section}.json")
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("proposal_sha256") is not None:
            # Repaired segments are meaningful only inside their accepted
            # proposal; never replay them as independent seeds.
            continue
        if pm.validate_segment_identity(payload, section=section, identity=identity,
                                     scope_id=scope_id):
            continue
        if routing_request is not None and pm.validate_segment_routing(
                payload, section=section, request=routing_request,
                flow_context=flow_context):
            continue
        if prepared is not None and pm.validate_segment_references(
                payload,
                section=section,
                prepared=prepared,
                available_source_paths=available_source_paths or [],
                available_contract_paths=available_contract_paths or [],
                available_test_paths=available_test_paths or [],
        ):
            continue
        if not isinstance(payload.get(payload_key), list):
            continue
        return payload
    return None


def _active_delivery_requirements(semantics: dict[str, Any]) -> list[dict[str, Any]]:
    return [row for row in semantics.get("requirements", [])
            if isinstance(row, dict)
            and row.get("delivery_relevant", True) is True
            and row.get("status", "active") == "active"
            and str(row.get("requirement_id") or "").strip()]

EXPORTS = ('planned_verification_errors', 'bind_planned_verification', 'bind_manifest_test_ids', 'load_reusable_segment', '_active_delivery_requirements',)
