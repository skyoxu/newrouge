"""Candidate admission error aggregation and semantic review issue formatting."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _capability_admission_binding_issues(
    root: Path,
    state: dict[str, Any],
    semantic_review: dict[str, Any],
    append_requirement_ids: set[str] | None,
) -> list[dict[str, str]]:
    if semantic_review.get("schema_version") != "newrouge.mvg-capability-admission.v1":
        return []
    from _capability_input_integrity import task_master_identity, task_master_rows
    from _mvg_capability_generation import capability_scopes, seed_proposal

    issues: list[dict[str, str]] = []
    prepared = pm._run_dir(root, str(state.get("run_id"))) / "analysis-input"
    task_master_path = prepared / "task-master.json"
    task_master_payload = pm.load_json(task_master_path, None) if task_master_path.is_file() else None
    rows_value = task_master_rows(task_master_payload) if isinstance(task_master_payload, dict) else []
    task_statuses = {
        task_master_identity(row): str(row.get("status", "")).lower()
        for row in rows_value
        if task_master_identity(row) is not None
    }
    expected_scopes = capability_scopes(
        pm.load_json(prepared / "capabilities.v1.json", {}),
        pm.load_json(prepared / "semantic-requirements.v1.json", {}),
        state.get("planning_scope"),
        task_statuses,
        prepared=prepared,
    )
    if append_requirement_ids is not None:
        matching = [
            index for index, scope in enumerate(expected_scopes)
            if set(scope["cumulative_requirement_ids"]) == append_requirement_ids
        ]
        count = len(semantic_review.get("scopes", []))
        if count - 1 not in matching:
            issues.append({"code": "capability_admission_prefix_scope_invalid", "path": "admission-review"})
        expected_scopes = expected_scopes[:count]
    if semantic_review.get("scopes") != expected_scopes or semantic_review.get("seed") != seed_proposal(state, prepared):
        issues.append({"code": "capability_admission_prepared_binding_invalid", "path": "admission-review"})
    return issues


def _semantic_review_admission_issues(
    root: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    semantic_review: dict[str, Any],
    *,
    append_requirement_ids: set[str] | None,
    check_originals: bool,
) -> list[dict[str, str]]:
    from _mvg_planning_review import semantic_review_errors

    issues = _capability_admission_binding_issues(root, state, semantic_review, append_requirement_ids)
    scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    allowed = append_requirement_ids if append_requirement_ids is not None else (
        set(scope.get("requirement_ids", [])) if scope else None
    )
    prepared = pm._run_dir(root, str(state.get("run_id"))) / "analysis-input"
    semantics = pm.load_json(prepared / "semantic-requirements.v1.json", None)
    if (
        not isinstance(semantics, dict)
        or not isinstance(semantics.get("requirements"), list)
        or not semantics["requirements"]
    ):
        issues.append({
            "code": "prepared_semantic_requirements_snapshot_missing_or_invalid",
            "path": "analysis-input/semantic-requirements.v1.json",
        })
        errors: list[str] = []
    else:
        errors = semantic_review_errors(
            state, proposal, semantic_review, semantics, allowed,
            root=root, prepared=prepared, check_originals=check_originals,
        )
    if any(str(error).startswith("semantic_review_blocked:") for error in errors):
        errors = [error for error in errors if error != "semantic_review_not_approved"]
    finding_detail = "; ".join(
        str(value).strip() for value in (semantic_review.get("findings") or [])
        if isinstance(value, str) and value.strip()
    )[:1000]
    for error in errors:
        issue: dict[str, str] = {"code": str(error), "path": "semantic-review"}
        if str(error).startswith("semantic_review_blocked:"):
            _, family, identifier = str(error).split(":", 2)
            key = "requirement_id" if family == "requirement_reviews" else "flow_id"
            row = next(
                (item for item in semantic_review.get(family, [])
                 if isinstance(item, dict) and str(item.get(key)) == identifier),
                {},
            )
            issue["detail"] = str(row.get("rationale") or "")
            issue["repair_action"] = str(row.get("repair_action") or "repair_sections")
            if finding_detail:
                issue["findings"] = finding_detail
        if finding_detail and str(error) == "semantic_review_not_approved":
            issue["detail"] = finding_detail
        issues.append(issue)
    return issues


def candidate_admission_errors(
    root: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    semantic_review: dict[str, Any] | None = None,
    *,
    append_requirement_ids: set[str] | None = None,
    check_originals: bool = True,
) -> list[dict[str, str]]:
    """Return ordered hard issues that prevent a proposal entering selection."""
    from _b_route_planning_runtime import enabled, machine, proof_errors

    if enabled(state):
        return (
            machine(root, state, proposal, check_originals=check_originals)
            if semantic_review is None
            else proof_errors(root, state, proposal, semantic_review, check_originals=check_originals)
        )
    validation = pm.validate_proposal(
        root, state, proposal,
        append_requirement_ids=append_requirement_ids,
        check_originals=check_originals,
    )
    issues: list[dict[str, str]] = [
        {"code": str(error), "path": "proposal"} for error in validation.get("errors", [])
    ]
    if int(validation.get("unresolved_gap_count", 0) or 0) > 0:
        issues.append({"code": "unresolved_planning_gaps", "path": "proposal.gaps"})
    if validation.get("status") == "passed":
        baseline = pm._run_dir(root, str(state.get("run_id"))) / "analysis-input/existing-manifest.json"
        if baseline.is_file():
            try:
                existing = pm.load_json(baseline, {})
                delta = pm.build_delta(existing, proposal)
                from update_mvg_baseline import apply_delta
                apply_delta(existing, delta, root=root, validate_final=True)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                issues.append({"code": "delta_validation_blocked", "path": "manifest", "detail": str(exc)})
    if semantic_review is not None:
        issues.extend(_semantic_review_admission_issues(
            root, state, proposal, semantic_review,
            append_requirement_ids=append_requirement_ids,
            check_originals=check_originals,
        ))
    seen: set[str] = set()
    ordered: list[dict[str, str]] = []
    for issue in issues:
        key = pm.admission_issue_id(issue.get("code", "issue"), issue.get("path", ""))
        if key not in seen:
            seen.add(key)
            ordered.append(issue)
    return ordered


EXPORTS = ("candidate_admission_errors",)
