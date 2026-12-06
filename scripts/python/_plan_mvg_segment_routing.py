"""Local routing validator for bounded MVG segment responses."""

from __future__ import annotations

from typing import Any

from _plan_mvg_runtime import pm


def _validate_change_reviews(
    value: dict[str, Any],
    section: str,
    incumbent: Any,
) -> tuple[list[str], set[str]]:
    errors: list[str] = []
    reviews = value.get("change_reviews", [])
    if incumbent is not None and not isinstance(value.get("change_reviews"), list):
        errors.append("segment_change_reviews_missing")
    review_ids: set[str] = set()
    for review in reviews if isinstance(reviews, list) else []:
        if not isinstance(review, dict):
            errors.append("segment_change_review_invalid")
            continue
        review_id = str(review.get("id") or "")
        if section != "flows" or not isinstance(incumbent, dict) or review_id != str(incumbent.get("id")):
            errors.append("segment_change_review_outside_scope")
        if review_id in review_ids:
            errors.append("segment_change_review_duplicate")
        review_ids.add(review_id)
        authority_review = review.get("authority_review")
        if (
            not str(review.get("reason") or "").strip()
            or not str(review.get("authority_ref") or "").strip()
            or not isinstance(authority_review, dict)
            or authority_review.get("status") != "reviewed"
            or not str(authority_review.get("rationale") or "").strip()
        ):
            errors.append("segment_change_review_invalid")
    return errors, review_ids


def _validate_flow_segment_row(
    row: dict[str, Any],
    request: dict[str, Any],
    *,
    scope_id: str,
    incumbent: Any,
    review_ids: set[str],
    allowed_requirements: set[str],
    allowed_capabilities: set[str],
    allowed_tasks: set[int],
) -> list[str]:
    errors: list[str] = []
    flow_id = str(row.get("id") or "")
    semantic_changed = isinstance(incumbent, dict) and (
        any(
            (key in incumbent) != (key in row) or incumbent.get(key) != row.get(key)
            for key in ("outcome", "requirement_ids", "capability_refs")
        )
        or pm._canonical_handoffs(incumbent.get("handoffs", []))
        != pm._canonical_handoffs(row.get("handoffs", []))
    )
    if semantic_changed and flow_id not in review_ids:
        errors.append(f"segment_flow_change_review_missing:{flow_id}")
    allow_exact_flow_id = bool(request.get("allow_exact_flow_id"))
    if scope_id and not (
        (allow_exact_flow_id and flow_id == scope_id)
        or (not allow_exact_flow_id and flow_id.startswith(scope_id + "-"))
    ):
        errors.append("segment_flow_id_outside_scope")
    requirement_ids = {str(item) for item in row.get("requirement_ids", [])}
    if not requirement_ids or not requirement_ids <= allowed_requirements:
        errors.append("segment_flow_requirements_outside_scope")
    capability_refs = {str(item) for item in row.get("capability_refs", [])}
    if not capability_refs or (allowed_capabilities and not capability_refs <= allowed_capabilities):
        errors.append("segment_flow_capabilities_outside_scope")
    task_values = row.get("task_ids", [])
    if not isinstance(task_values, list) or any(type(item) is not int or item not in allowed_tasks for item in task_values):
        errors.append("segment_flow_tasks_outside_scope")
    allowed_test_ids = {str(v) for v in request.get("test_ids", []) if str(v).strip()}
    if allowed_test_ids and any(str(v) not in allowed_test_ids for v in (row.get("test_ids") or [])):
        errors.append("segment_flow_tests_outside_scope")
    raw_test_ids = {str(v) for v in request.get("test_ids", [])}
    for handoff in row.get("handoffs", []) if isinstance(row.get("handoffs"), list) else []:
        if not isinstance(handoff, dict):
            continue
        if any(
            type(handoff.get(key)) is not int or handoff.get(key) not in set(task_values)
            for key in ("producer_task", "consumer_task", "owner_task")
        ):
            errors.append("segment_handoff_tasks_outside_flow")
        if raw_test_ids and any(str(v) not in raw_test_ids for v in (handoff.get("test_ids") or [])):
            errors.append("segment_handoff_tests_outside_scope")
    return errors


def _validate_coverage_segment_row(
    row: dict[str, Any],
    request: dict[str, Any],
    *,
    flow_context: list[dict[str, Any]] | None,
    known_flow_ids: set[str],
    allowed_requirements: set[str],
    allowed_capabilities: set[str],
    allowed_tasks: set[int],
) -> list[str]:
    errors: list[str] = []
    rid = str(row.get("requirement_id") or "")
    if rid not in allowed_requirements:
        errors.append("segment_coverage_requirement_outside_scope")
    task_id = row.get("task_id")
    if task_id is not None and (type(task_id) is not int or task_id not in allowed_tasks):
        errors.append("segment_coverage_task_outside_scope")
    capability_ref = row.get("capability_ref")
    if capability_ref is not None and str(capability_ref) not in allowed_capabilities:
        errors.append("segment_coverage_capability_outside_scope")
    disposition = row.get("disposition")
    flow_id = row.get("flow_id")
    verification_ref = row.get("verification_ref")
    authority_ref = row.get("authority_ref")
    if disposition == "flow":
        flow_row = next(
            (flow for flow in (flow_context or [])
             if isinstance(flow, dict) and str(flow.get("id") or "") == str(flow_id or "")),
            None,
        )
        if not isinstance(flow_id, str) or not flow_id.strip() or flow_id not in known_flow_ids:
            errors.append("segment_coverage_flow_route_invalid")
        elif (
            rid not in {str(v) for v in (flow_row or {}).get("requirement_ids", [])}
            or str(capability_ref or "") not in {str(v) for v in (flow_row or {}).get("capability_refs", [])}
            or (type(task_id) is not int or task_id not in (flow_row or {}).get("task_ids", []))
        ):
            errors.append("segment_coverage_flow_membership_invalid")
        if verification_ref not in (None, "") or authority_ref not in (None, ""):
            errors.append("segment_coverage_flow_file_refs_forbidden")
    elif disposition == "other_verification":
        if flow_id not in (None, ""):
            errors.append("segment_coverage_other_verification_flow_forbidden")
        if not isinstance(verification_ref, str) or not verification_ref.strip():
            errors.append("segment_coverage_verification_ref_missing")
        if authority_ref not in (None, ""):
            errors.append("segment_coverage_other_verification_authority_forbidden")
        requirement_row = next(
            (item for item in request.get("requirements", [])
             if isinstance(item, dict) and str(item.get("requirement_id") or "") == rid),
            None,
        )
        allowed_sinks = {
            str(item.get("sink_id") or item.get("id") if isinstance(item, dict) else item)
            for item in (requirement_row or {}).get("non_task_sinks", [])
            if str((item.get("sink_id") or item.get("id")) if isinstance(item, dict) else (item or "")).strip()
        }
        if not allowed_sinks:
            errors.append("segment_coverage_other_verification_sink_unavailable")
        elif str(row.get("sink_id") or "") not in allowed_sinks:
            errors.append("segment_coverage_other_verification_sink_invalid")
    elif disposition == "deferred":
        if flow_id not in (None, ""):
            errors.append("segment_coverage_deferred_flow_forbidden")
        if not isinstance(authority_ref, str) or not authority_ref.strip():
            errors.append("segment_coverage_authority_ref_missing")
        if verification_ref not in (None, ""):
            errors.append("segment_coverage_deferred_verification_forbidden")
    return errors


def _validate_test_segment_row(
    row: dict[str, Any],
    request: dict[str, Any],
    *,
    scope_id: str,
    flow_scope_ids: set[str],
    known_flow_ids: set[str],
    flow_context: list[dict[str, Any]] | None,
) -> list[str]:
    errors: list[str] = []
    flow_id = str(row.get("flow_id") or "")
    exact_flow_ids = set(flow_scope_ids) if request.get("allow_exact_flow_id") else set()
    if flow_scope_ids and not (
        (flow_id in exact_flow_ids)
        if request.get("allow_exact_flow_id")
        else any(flow_id.startswith(scope + "-") for scope in flow_scope_ids)
    ):
        errors.append("segment_test_flow_outside_scope")
    if known_flow_ids and flow_id not in known_flow_ids:
        errors.append("segment_test_flow_unknown")
    allowed_test_paths = {
        str(value).replace("\\", "/") for value in request.get("test_paths", []) if str(value).strip()
    }
    extension = bool(
        request.get("allow_planned_verification")
        and str(row.get("id") or "").startswith(f"verify-{flow_id}-")
    )
    if allowed_test_paths and not extension and str(row.get("path") or "").replace("\\", "/") not in allowed_test_paths:
        errors.append("segment_test_path_outside_scope")
    test_id = str(row.get("id") or "")
    exact_test_ids = {str(value) for value in request.get("test_ids", [])}
    if scope_id and not (
        (request.get("allow_exact_test_id") and test_id in exact_test_ids)
        or extension
        or (not request.get("allow_exact_test_id") and test_id.startswith(scope_id + "-"))
    ):
        errors.append("segment_test_id_outside_scope")
    if extension:
        flow = next((flow for flow in (flow_context or []) if flow.get("id") == flow_id), {})
        errors.extend(pm.planned_verification_errors(row, flow))
    return errors


def validate_segment_routing(
    value: dict[str, Any],
    *,
    section: str,
    request: dict[str, Any],
    flow_context: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Reject valid JSON that escaped the requested segment route."""
    rows = value.get({"flows": "flows", "coverage": "coverage_table",
                      "entrypoints": "entrypoints", "tests": "tests"}.get(section, ""), [])
    if not isinstance(rows, list):
        return []
    allowed_requirements = {str(item) for item in request.get("requirement_ids", [])}
    allowed_tasks = {int(item) for item in request.get("task_ids", []) if type(item) is int}
    allowed_capabilities = {
        str(row.get("capability_id")) for row in request.get("capabilities", [])
        if isinstance(row, dict) and str(row.get("capability_id") or "").strip()
    }
    for requirement in request.get("requirements", []):
        if isinstance(requirement, dict):
            allowed_capabilities.update(
                str(item) for item in requirement.get("capability_refs", []) if str(item).strip()
            )
    scope_id = str(request.get("scope_id") or "")
    flow_scope_ids = {str(item) for item in request.get("flow_scope_ids", [])}
    known_flow_ids = {
        str(row.get("id")) for row in (flow_context or [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }
    incumbent = request.get("incumbent_flow")
    errors, review_ids = _validate_change_reviews(value, section, incumbent)
    if pm.ROUTE_FIELD in value:
        errors.extend(pm.route_errors(
            {**value, "manifest_candidate": {"flows": rows if section == "flows" else (flow_context or [])}},
            allowed_requirements,
        ))
    for row in rows:
        if not isinstance(row, dict):
            continue
        if section == "flows":
            errors.extend(_validate_flow_segment_row(
                row, request, scope_id=scope_id, incumbent=incumbent, review_ids=review_ids,
                allowed_requirements=allowed_requirements, allowed_capabilities=allowed_capabilities,
                allowed_tasks=allowed_tasks,
            ))
        elif section == "coverage":
            errors.extend(_validate_coverage_segment_row(
                row, request, flow_context=flow_context, known_flow_ids=known_flow_ids,
                allowed_requirements=allowed_requirements, allowed_capabilities=allowed_capabilities,
                allowed_tasks=allowed_tasks,
            ))
        elif section == "entrypoints":
            owner_task = row.get("owner_task")
            if type(owner_task) is not int or owner_task not in allowed_tasks:
                errors.append("segment_entrypoint_owner_outside_scope")
            if "flow_ids" in row and (not row["flow_ids"] or not set(row["flow_ids"]).issubset(known_flow_ids)):
                errors.append("segment_entrypoint_flow_outside_scope")
        elif section == "tests":
            errors.extend(_validate_test_segment_row(
                row, request, scope_id=scope_id, flow_scope_ids=flow_scope_ids,
                known_flow_ids=known_flow_ids, flow_context=flow_context,
            ))
    return sorted(set(errors))


EXPORTS = ("validate_segment_routing",)
