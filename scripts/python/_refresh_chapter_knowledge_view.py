"""Construct accepted topology views and task projections."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _mark_reconciliation_view(view, reconciliation, readiness):
    reconciliation_summary = (
        reconciliation.get("summary", {})
        if isinstance(reconciliation, dict)
        and isinstance(reconciliation.get("summary"), dict)
        else {}
    )
    readiness_value = (
        str(readiness.get("readiness") or "UNKNOWN")
        if isinstance(readiness, dict)
        else "UNKNOWN"
    )
    if not isinstance(reconciliation, dict):
        reconciliation_status = "missing"
    elif int(reconciliation_summary.get("conflicts") or 0) > 0:
        reconciliation_status = "conflict"
    elif int(reconciliation_summary.get("invented") or 0) > 0:
        reconciliation_status = "invented"
    elif any(
        int(reconciliation_summary.get(key) or 0) > 0
        for key in ("missing", "partial", "orphan_delivery_semantic", "orphan_acceptance")
    ):
        reconciliation_status = "partial"
    elif readiness_value in {"READY", "CONCERNS"} and bool(
        readiness.get("closure_allowed") if isinstance(readiness, dict) else False
    ):
        reconciliation_status = "stabilized"
    else:
        reconciliation_status = "partial"
    view["chapter_run"]["reconciliation_status"] = reconciliation_status
    view["chapter_run"]["readiness"] = readiness_value
    view["chapter_run"]["extraction_b_snapshot_id"] = (
        reconciliation.get("extraction_b_snapshot_id") if isinstance(reconciliation, dict) else None
    )
    view.setdefault("summary", {})["chapter5_reconciliation_status"] = reconciliation_status
    view["summary"]["chapter5_readiness"] = readiness_value
    view["reconciliation"] = {
        "summary": reconciliation_summary,
        "findings": reconciliation.get("findings", []) if isinstance(reconciliation, dict) else [],
        "dependency_corrections": reconciliation.get("dependency_corrections", []) if isinstance(reconciliation, dict) else [],
        "overlap_reviews": reconciliation.get("overlap_reviews", []) if isinstance(reconciliation, dict) else [],
        "readiness": readiness_value,
        "closure_allowed": readiness.get("closure_allowed", False) if isinstance(readiness, dict) else False,
    }


def workspace_revision(
    m,
    source: str,
    trigger_run_id: str,
    source_revision: str,
    conservation_report: dict[str, Any],
) -> str:
    binding = {
        "source": source,
        "trigger_run_id": trigger_run_id,
        "source_revision": source_revision,
        "report_status": conservation_report.get("status"),
        "blocking_counts": conservation_report.get("blocking_counts", {}),
    }
    raw = m.json.dumps(binding, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "workspace:" + m.hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def task_details_from_candidates(m, candidates: dict[str, Any]) -> list[dict[str, Any]]:
    details = []
    for row in candidates.get("candidates", []):
        if not isinstance(row, dict) or row.get("id") is None:
            continue
        task = dict(row)
        task["id"] = str(row["id"])
        details.append({"task": task, "mappings": {}, "godot": {"status": "unmapped", "scenes": []}})
    return details


def task_details_from_task_views(m, root: Path, candidates: dict[str, Any]) -> list[dict[str, Any]]:
    candidate_by_id = {
        str(row.get("id")): dict(row)
        for row in candidates.get("candidates", [])
        if isinstance(row, dict) and row.get("id") is not None
    }
    details: dict[str, dict[str, Any]] = {}
    for view_path_value in m.DEFAULT_TASK_VIEWS:
        view_path = m.Path(view_path_value)
        payload = m.load_json(root / view_path, [])
        if not isinstance(payload, list):
            continue
        view_name = view_path.stem
        for row in payload:
            if not isinstance(row, dict):
                continue
            raw_id = row.get("taskmaster_id") if row.get("taskmaster_id") is not None else row.get("id")
            if raw_id is None:
                continue
            task_id = str(raw_id)
            if task_id.endswith(".0"):
                task_id = task_id[:-2]
            detail = details.setdefault(task_id, {
                "task": {"id": task_id},
                "mappings": {"tasks_back": [], "tasks_gameplay": []},
                "godot": {"status": "unmapped", "scenes": []},
            })
            merged = detail["task"]
            merged.update(candidate_by_id.get(task_id, {}))
            for field in (
                "title", "status", "semantic_refs", "requirement_ids", "capability_refs",
                "overlay_refs", "contractRefs", "overlay_requirement_refs",
                "contract_requirement_refs", "acceptance", "test_refs",
            ):
                if field in row and row.get(field) not in (None, [], {}, ""):
                    merged[field] = row.get(field)
            detail["mappings"].setdefault(view_name, []).append(row)
    for task_id, candidate in candidate_by_id.items():
        if task_id not in details:
            task = dict(candidate)
            task["id"] = task_id
            details[task_id] = {"task": task, "mappings": {}, "godot": {"status": "unmapped", "scenes": []}}
    return list(details.values())


def view_problems(m, report: dict[str, Any], triplet_status: str, source: str) -> list[dict[str, Any]]:
    problems = []
    for family, count in report.get("blocking_counts", {}).items():
        if isinstance(count, int) and count > 0:
            problems.append({"kind": family, "count": count})
    if source == "chapter3" and triplet_status != "passed":
        problems.append({"kind": "triplet_baseline_not_passed", "status": triplet_status})
    return problems


def build_workspace_view(
    m,
    source: str,
    trigger_run_id: str,
    source_manifest: dict[str, Any],
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    capabilities: dict[str, Any],
    edges: dict[str, Any],
    candidates: dict[str, Any],
    report: dict[str, Any],
    triplet_status: str,
    view_kind: str,
    closure_passed_override: bool | None,
    task_details_override: list[dict[str, Any]] | None,
    reconciliation: dict[str, Any] | None,
    readiness: dict[str, Any] | None,
) -> dict[str, Any]:
    source_revision = str(
        ledger.get("source_revision")
        or source_manifest.get("source_revision")
        or semantics.get("source_revision")
        or "unknown"
    )
    revision = m.workspace_revision(source, trigger_run_id, source_revision, report)
    identity = {
        "kind": "workspace",
        "revision": revision,
        "trigger_run_id": trigger_run_id,
        "chapter_source": source,
        "source_revision": source_revision,
    }
    manifest = {
        "schema_version": "newrouge.semantic-topology-manifest.v1",
        "source_revision": source_revision,
        "source_manifest_sha256": source_manifest.get("manifest_sha256")
        or ledger.get("source_manifest_sha256"),
        "schema_revision": "v1",
        "generator_revision": "chapter-closure-refresh-v1",
        "artifacts": {},
    }
    view = m.build_topology_view(
        identity,
        manifest,
        ledger,
        semantics,
        capabilities,
        edges,
        task_details_override if task_details_override is not None else m.task_details_from_candidates(candidates),
        m.view_problems(report, triplet_status, source),
    )
    report_passed = report.get("status") == "passed"
    closure_passed = (
        bool(closure_passed_override)
        if closure_passed_override is not None
        else report_passed and triplet_status == "passed"
    )
    view["workspace_view"] = view_kind
    view["chapter_run"] = {
        "source": source,
        "trigger_run_id": trigger_run_id,
        "conservation_status": report.get("status", "unknown"),
        "triplet_status": triplet_status,
        "closure_passed": closure_passed,
    }
    if source == "chapter5":
        _mark_reconciliation_view(view, reconciliation, readiness)
    view["status"] = "passed" if closure_passed else "concern"
    if not closure_passed:
        view["fresh"] = False
    return view
