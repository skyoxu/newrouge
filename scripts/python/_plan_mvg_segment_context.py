"""Frozen baseline preservation, segment scopes, test requests, and model context writer."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def preserve_frozen_manifest_baseline(proposal: dict[str, Any],
                                      baseline: dict[str, Any] | None,
                                      planning_scope: dict[str, Any] | None) -> dict[str, Any]:
    """Keep an existing cumulative manifest immutable inside a frozen run.

    Model sections may still provide coverage and explanatory proposal fields,
    but an existing flow/test is an executable regression baseline. Replacing
    its handoffs or weakening an implemented test would make a planning run
    silently rewrite the acceptance contract.
    """
    if not isinstance(baseline, dict) or not isinstance(planning_scope, dict):
        return proposal
    manifest = proposal.get("manifest_candidate")
    if not isinstance(manifest, dict):
        return proposal
    baseline_flows = {
        str(row.get("id")): row
        for row in baseline.get("flows", [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }
    baseline_tests = {
        str(row.get("id")): row
        for row in baseline.get("tests", [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }
    allowed_flow_ids = [str(value) for value in planning_scope.get("flow_ids", [])]
    allowed_test_ids = set(str(value) for value in planning_scope.get("test_ids", []))
    reviewed_changes = {
        str(row.get("id"))
        for row in proposal.get("change_reviews", [])
        if isinstance(row, dict)
        and str(row.get("id") or "").strip()
        and str(row.get("reason") or "").strip()
        and str(row.get("authority_ref") or "").strip()
        and isinstance(row.get("authority_review"), dict)
        and row["authority_review"].get("status") == "reviewed"
        and str(row["authority_review"].get("rationale") or "").strip()
    }
    if allowed_flow_ids:
        preserved_flows = []
        candidate_flows = {
            str(row.get("id")): row
            for row in manifest.get("flows", [])
            if isinstance(row, dict) and str(row.get("id") or "").strip()
        }
        for flow_id in allowed_flow_ids:
            baseline_flow = baseline_flows.get(flow_id)
            if baseline_flow is None:
                continue
            merged = json.loads(json.dumps(candidate_flows.get(flow_id, {})))
            # Keep the cumulative route contract and evidence inventory byte-
            # stable, while retaining model-owned semantic membership fields
            # needed to account for the frozen Requirement rows.
            for key in ("id", "task_ids", "source_paths", "test_ids"):
                if key in baseline_flow:
                    merged[key] = json.loads(json.dumps(baseline_flow[key]))
            if flow_id not in reviewed_changes or "handoffs" not in merged:
                merged["handoffs"] = deepcopy(baseline_flow.get("handoffs", []))
            if flow_id not in reviewed_changes:
                for key in ("requirement_ids", "capability_refs"):
                    if key in baseline_flow:
                        merged[key] = json.loads(json.dumps(baseline_flow[key]))
            preserved_flows.append(merged)
        manifest["flows"] = preserved_flows
        coverage = manifest.setdefault("coverage", {})
        if isinstance(coverage, dict):
            coverage["required_flow_ids"] = list(allowed_flow_ids)
    if allowed_test_ids:
        manifest["tests"] = [
            json.loads(json.dumps(baseline_tests[test_id]))
            for test_id in sorted(allowed_test_ids)
            if test_id in baseline_tests
        ]
        proposal["tests"] = json.loads(json.dumps(manifest["tests"]))
    return proposal


def build_segment_scope(semantics: dict[str, Any], task_ids: list[int], *, batch_size: int = 24,
                        allowed_requirement_ids: set[str] | None = None) -> list[dict[str, Any]]:
    requirements = [str(row.get("requirement_id")) for row in pm._active_delivery_requirements(semantics)
                    if allowed_requirement_ids is None or str(row.get("requirement_id")) in allowed_requirement_ids]
    scopes = []
    for start in range(0, len(requirements), max(1, batch_size)):
        scopes.append({"requirements": requirements[start:start + batch_size], "task_ids": task_ids})
    return scopes


def build_test_segment_requests(flow_scopes: list[dict[str, Any]],
                                planning_scope: dict[str, Any] | None = None,
                                existing_manifest: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Route each test-generation request to exactly one Capability flow.

    A multi-flow test batch lets a model accidentally copy tests across flow
    boundaries.  Keeping one flow per request makes the route deterministic and
    gives frozen manifests their exact incumbent test IDs.
    """
    tests_by_flow = {
        str(row.get("id")): [str(value) for value in (row.get("test_ids") or [])
                              if str(value).strip()]
        for row in (existing_manifest or {}).get("flows", [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }
    requests: list[dict[str, Any]] = []
    for index, scope in enumerate(flow_scopes, start=1):
        flow_id = str(scope.get("scope_id") or "")
        frozen_test_ids = tests_by_flow.get(flow_id, []) if planning_scope is not None else []
        requests.append({
            "section": "tests",
            "scope_id": f"tests-{index:02d}",
            "requirements": [],
            "requirement_ids": [],
            "task_ids": sorted({int(task_id) for task_id in scope.get("task_ids", [])
                                 if type(task_id) is int}),
            "flow_scope_ids": [flow_id],
            "allow_exact_flow_id": planning_scope is not None,
            "allow_exact_test_id": planning_scope is not None,
            "test_ids": frozen_test_ids if planning_scope is not None else [],
            "test_paths": sorted(planning_scope.get("test_paths", [])) if planning_scope else [],
            "allow_planned_verification": bool(planning_scope and planning_scope.get("allow_planned_verification")),
        })
    return requests


def build_manifest_skeleton(run_id: str, flows: list[dict[str, Any]],
                            task_statuses: dict[str, str]) -> dict[str, Any]:
    """Create only the structural manifest envelope; journey semantics stay LLM-owned."""
    flow_ids = [str(row.get("id")) for row in flows if isinstance(row, dict)]
    flow_tasks = {
        int(task_id)
        for flow in flows if isinstance(flow, dict)
        for task_id in flow.get("task_ids", [])
        if type(task_id) is int
    }

    role_tasks = {
        int(task_id)
        for flow in flows if isinstance(flow, dict)
        for handoff in flow.get("handoffs", []) if isinstance(handoff, dict)
        for task_id in (handoff.get("producer_task"), handoff.get("consumer_task"))
        if type(task_id) is int
    }
    blockers = sorted(task_id for task_id in flow_tasks & role_tasks
                      if str(task_statuses.get(str(task_id), "")).lower() != "done")
    return {
        "schema_version": "newrouge.mvg-integration.v1",
        "mvg_id": str(run_id).lower(),
        "coverage": {
            "mode": "pilot",
            "scope_id": str(run_id).lower(),
            "required_flow_ids": flow_ids,
            "blocking_task_ids": blockers,
            "excluded_claims": ["Planning does not establish runtime verification."],
        },
        "flows": flows,
        "tests": [],
    }


def write_model_context(run_dir: Path, workspace: Path, semantics: dict[str, Any],
                        task_ids: list[int]) -> Path:
    """Write a bounded, derived context view without changing prepared identity."""
    input_dir = run_dir / "analysis-input"
    capabilities = pm.load_json(input_dir / "capabilities.v1.json", {})
    master = pm.load_json(input_dir / "task-master.json", {})
    task_id_set = set(task_ids)
    task_rows = [row for row in (master.get("master", {}) or {}).get("tasks", [])
                 if isinstance(row, dict) and int(row.get("id", -1)) in task_id_set]
    views = []
    for name in ("tasks_back.json", "tasks_gameplay.json"):
        payload = pm.load_json(input_dir / "task-views" / name, [])
        for row in payload:
            if not isinstance(row, dict) or int(row.get("taskmaster_id", -1)) not in task_id_set:
                continue
            views.append({key: row.get(key) for key in (
                "taskmaster_id", "semantic_refs", "capability_refs",
                "contractRefs", "source_refs", "test_refs")})
    test_views = []
    for name in ("tasks_back.json", "tasks_gameplay.json"):
        payload = pm.load_json(input_dir / "task-views" / name, [])
        for row in payload:
            if not isinstance(row, dict) or int(row.get("taskmaster_id", -1)) not in task_id_set:
                continue
            test_views.append({"taskmaster_id": row.get("taskmaster_id"),
                               "test_refs": row.get("test_refs", [])})
    context = {
        "schema_version": "newrouge.mvg-model-context.v1",
        "requirements": [{key: row.get(key) for key in (
            "requirement_id", "kind", "statement", "capability_ids", "priority", "owner_hint")}
                          for row in semantics.get("requirements", [])
                          if isinstance(row, dict) and row.get("delivery_relevant", True) is True
                          and row.get("status", "active") == "active"],
        "capabilities": [{key: row.get(key) for key in (
            "capability_id", "title", "description", "requirement_ids", "boundary_rationale")}
                         for row in capabilities.get("capabilities", []) if isinstance(row, dict)],
        "task_master": [{key: row.get(key) for key in ("id", "title", "status")}
                        for row in task_rows],
        "task_views": views,
        "declared_contract_refs": sorted({str(value) for row in views for value in pm._list_field(row, "contractRefs") if str(value).strip()}),
    }
    path = workspace / "model-context.json"
    pm.atomic_json(path, context)
    pm.atomic_json(workspace / "test-context.json", {
        "schema_version": "newrouge.mvg-test-context.v1",
        "task_views": test_views,
        "declared_test_refs": sorted({str(value) for row in test_views for value in pm._list_field(row, "test_refs") if str(value).strip()}),
    })
    return path

EXPORTS = ('preserve_frozen_manifest_baseline', 'build_segment_scope', 'build_test_segment_requests', 'build_manifest_skeleton', 'write_model_context',)
