"""Proposal assembly for segmented MVG planning."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _assemble_segmented_proposal(
    run_dir: Path,
    workspace: Path,
    state: dict[str, Any],
    *,
    identity: str,
    attempt: int,
    segments: list[dict[str, Any]],
    base_proposal: dict[str, Any] | None,
    planning_scope: dict[str, Any] | None,
    frozen_manifest: dict[str, Any],
    final_projection: dict[str, Any] | None,
) -> Path:
    from _capability_input_integrity import task_master_identity, task_master_rows

    flow_rows = [
        row for seg in segments if seg.get("section") == "flows"
        for row in (seg.get("flows", []) or []) if isinstance(row, dict)
    ]
    status_path = run_dir / "analysis-input/task-master.json"
    status_payload = pm.load_json(status_path, None) if status_path.is_file() else None
    status_rows = task_master_rows(status_payload) if isinstance(status_payload, dict) else []
    task_statuses = {
        task_master_identity(row): str(row.get("status", "")).lower()
        for row in status_rows if isinstance(row, dict) and task_master_identity(row) is not None
    }
    existing_manifest = pm.load_json(run_dir / "analysis-input/existing-manifest.json", None)
    baseline_flow_ids = {
        str(row.get("id")) for row in (existing_manifest or {}).get("flows", [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    } if isinstance(existing_manifest, dict) else set()
    manifest_base = existing_manifest if isinstance(existing_manifest, dict) else pm.build_manifest_skeleton(
        str(state.get("run_id")), flow_rows, task_statuses,
    )
    base: dict[str, Any] = {
        "schema_version": pm.PROPOSAL_SCHEMA, "analysis_identity_sha256": identity,
        "planning_status": "ready_for_validation", "manifest_candidate": manifest_base,
        "coverage_table": [], "entrypoints": [], "gaps": [],
        "manual_obligations": [], "change_reviews": [], "retirement_reviews": [],
        "coverage_review": {}, "notes": [],
    }
    if base_proposal:
        base = pm.merge_planning_segments(base_proposal, [])
    assembled = pm.merge_planning_segments(base, segments)
    cov_payload = pm.load_json(run_dir / "coverage-skeleton.json", None)
    if cov_payload is None:
        cov_payload = pm.load_json(run_dir / "analysis-input/coverage-skeleton.json", {})
    ep_payload = pm.load_json(run_dir / "entrypoint-skeleton.json", None)
    if ep_payload is None:
        ep_payload = pm.load_json(run_dir / "analysis-input/entrypoint-skeleton.json", {})
    skeleton_cov = cov_payload.get("rows", []) if isinstance(cov_payload, dict) else (cov_payload or [])
    skeleton_ep = ep_payload.get("rows", []) if isinstance(ep_payload, dict) else (ep_payload or [])
    assembled["coverage_table"] = pm.merge_planning_segments(
        {"coverage_table": skeleton_cov}, [{"coverage_table": assembled.get("coverage_table", [])}],
    ).get("coverage_table", skeleton_cov)
    assembled["entrypoints"] = pm.merge_planning_segments(
        {"entrypoints": skeleton_ep}, [{"entrypoints": assembled.get("entrypoints", [])}],
    ).get("entrypoints", skeleton_ep)
    pm.bind_manifest_test_ids(assembled, preserve_flow_ids=baseline_flow_ids)
    if planning_scope is not None:
        allowed_flows = set(planning_scope.get("flow_ids", []))
        if allowed_flows:
            base_flows = {str(r.get("id")): r for r in (base.get("manifest_candidate", {}).get("flows", []) or []) if isinstance(r, dict)}
            merged_flows = {str(r.get("id")): r for r in assembled.get("manifest_candidate", {}).get("flows", []) if isinstance(r, dict) and str(r.get("id")) in allowed_flows}
            for fid, row in base_flows.items():
                if fid in allowed_flows and fid not in merged_flows:
                    merged_flows[fid] = row
            assembled["manifest_candidate"]["flows"] = [merged_flows[k] for k in planning_scope["flow_ids"] if k in merged_flows]
            assembled["manifest_candidate"].setdefault("coverage", {})["required_flow_ids"] = list(planning_scope["flow_ids"])
        if final_projection is not None and final_projection.get("tests") is not None:
            baseline_tests = deepcopy(final_projection["tests"])
            baseline_ids = {str(r.get("id")) for r in baseline_tests}
            assembled["tests"] = baseline_tests + [r for r in assembled.get("tests", []) if str(r.get("id")) not in baseline_ids]
            if planning_scope.get("allow_planned_verification"):
                pm.bind_planned_verification(assembled, frozen_manifest)
    assembled.setdefault("manifest_candidate", {})["tests"] = assembled.get("tests", [])
    output = workspace / f"proposal-attempt-{attempt}.json"
    pm.atomic_json(output, assembled)
    return output


EXPORTS = ()
