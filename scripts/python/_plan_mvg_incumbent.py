"""Incumbent manifest projection into the comparative MVG proposal envelope."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _incumbent_coverage_row(
    rid: str,
    flows: list[dict[str, Any]],
    cap_membership: dict[str, set[str]],
    task_members: dict[int, set[str]],
) -> dict[str, Any]:
    for flow in flows:
        if rid not in {str(value) for value in flow.get("requirement_ids", [])}:
            continue
        capability_ref = next(
            (str(v) for v in flow.get("capability_refs", []) if rid in cap_membership.get(str(v), set())),
            None,
        )
        task_id = next(
            (int(v) for v in flow.get("task_ids", []) if rid in task_members.get(int(v), set()) or not task_members),
            None,
        )
        if capability_ref and task_id is not None:
            return {
                "requirement_id": rid, "flow_id": str(flow.get("id")),
                "capability_ref": capability_ref, "task_id": task_id,
                "disposition": "flow", "rationale": "Retained from the current MVG incumbent manifest.",
                "sink_id": None, "verification_ref": None, "authority_ref": None, "authority_review": None,
            }
    return {
        "requirement_id": rid, "flow_id": None, "capability_ref": None, "task_id": None,
        "disposition": "deferred",
        "rationale": "Incumbent manifest does not expose a complete reviewed route for this Requirement.",
        "sink_id": None, "verification_ref": None, "authority_ref": None, "authority_review": None,
    }


def _build_incumbent_proposal(
    root: Path,
    run_dir: Path,
    state: dict[str, Any],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """Project the current manifest into the proposal envelope for comparison."""
    semantics = pm.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
    capabilities = pm.load_json(run_dir / "analysis-input/capabilities.v1.json", {})
    task_views: list[dict[str, Any]] = []
    for name in ("tasks_back.json", "tasks_gameplay.json"):
        payload = pm.load_json(run_dir / "analysis-input/task-views" / name, [])
        if isinstance(payload, list):
            task_views.extend(row for row in payload if isinstance(row, dict))
    active = pm._active_delivery_requirements(semantics)
    planning_scope = state.get("planning_scope")
    if isinstance(planning_scope, dict):
        scoped_ids = {str(value) for value in planning_scope.get("requirement_ids", [])}
        active = [row for row in active if str(row.get("requirement_id")) in scoped_ids]
    cap_membership = {
        str(row.get("capability_id")): {str(value) for value in row.get("requirement_ids", [])}
        for row in capabilities.get("capabilities", [])
        if isinstance(row, dict) and str(row.get("capability_id") or "").strip()
    }
    task_members: dict[int, set[str]] = {}
    for row in task_views:
        if isinstance(row.get("taskmaster_id"), int):
            task_members.setdefault(int(row["taskmaster_id"]), set()).update(
                str(value) for value in row.get("semantic_refs", row.get("requirement_ids", []))
            )
    flows = [row for row in manifest.get("flows", []) if isinstance(row, dict)]
    coverage = [_incumbent_coverage_row(str(req.get("requirement_id")), flows, cap_membership, task_members) for req in active]
    entrypoints = pm.load_json(run_dir / "analysis-input/entrypoint-skeleton.json", {})
    return {
        "schema_version": pm.PROPOSAL_SCHEMA,
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "planning_status": "ready_for_validation",
        "manifest_candidate": deepcopy(manifest),
        "coverage_table": coverage,
        "entrypoints": entrypoints.get("rows", []) if isinstance(entrypoints, dict) else [],
        "gaps": [],
        "manual_obligations": [],
        "change_reviews": [],
        "retirement_reviews": [],
        "coverage_review": {},
        "notes": ["Current MVG incumbent projected for comparative evaluation; no Capability membership was inferred."],
    }


EXPORTS = ("_build_incumbent_proposal",)
