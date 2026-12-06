"""Semantic review error classification, shape validation, and output schema."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from _plan_mvg_runtime import pm


def _compact_exception_message(value: Any, limit: int = pm.MVG_ERROR_MESSAGE_LIMIT) -> str:
    """Keep durable attempt logs diagnostic without persisting runner payloads."""
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    suffix = " ...[truncated]"
    available = max(0, limit - len(suffix))
    markers = (
        "Input exceeds the maximum length",
        "maximum context length",
        "stream disconnected",
        "timed out",
    )
    for marker in markers:
        index = text.lower().find(marker.lower())
        if index >= 0:
            start = max(0, index - 240)
            return (text[start:start + available] + suffix).strip()
    return text[:available].rstrip() + suffix


def classify_review_error(exc: BaseException) -> str:
    """Return a stable machine-readable class for one isolated review failure."""
    text = str(exc)
    lowered = text.lower()
    if isinstance(exc, pm.MVGGenerationStoppedError):
        return "candidate_sibling_execution_failed"
    if isinstance(exc, pm.MVGCandidateInvocationBudgetError):
        return exc.error_type
    if isinstance(exc, pm.MVGSegmentRoutingError):
        return "candidate_segment_route_invalid"
    if ("input exceeds the maximum length" in lowered
            or "maximum context length" in lowered
            or "bounded mvg review workspace exceeds" in lowered):
        return "runner_input_too_large"
    if "stream disconnected" in lowered or "connection reset" in lowered:
        return "runner_stream_disconnected"
    if isinstance(exc, TimeoutError) or "timed out" in lowered or "timeout" in lowered:
        return "runner_timeout"
    if "output schema" in lowered or "json schema" in lowered:
        return "runner_output_schema_invalid"
    if "json" in lowered or "model output" in lowered:
        return "runner_invalid_json"
    if "identity" in lowered:
        return "runner_identity_invalid"
    return "runner_execution_failed"


def validate_review_shape(state: dict[str, Any], proposal: dict[str, Any], review: dict[str, Any], *,
                          requirement_ids: set[str], flow_ids: set[str],
                          check_identity: bool = True, check_accounting: bool = True) -> list[str]:
    """Validate the review envelope before treating it as a semantic verdict.

    This is intentionally stricter than the semantic review gate: malformed or
    incomplete model output is a runner/schema failure and may be retried. A
    structurally valid ``blocked`` verdict remains a semantic finding and is
    not retried automatically.
    """
    errors: list[str] = []
    if review.get("schema_version") != "newrouge.mvg-semantic-review.v1":
        errors.append("semantic_review_schema_mismatch")
    if check_identity and review.get("analysis_identity_sha256") != state.get("analysis_identity_sha256"):
        errors.append("semantic_review_analysis_identity_mismatch")
    if check_identity and review.get("proposal_sha256") != pm.canonical_sha(proposal):
        errors.append("semantic_review_proposal_identity_mismatch")
    if review.get("verdict") not in {"approved", "blocked"}:
        errors.append("semantic_review_verdict_invalid")
    findings = review.get("findings")
    if not isinstance(findings, list):
        errors.append("semantic_review_findings_not_array")
    elif review.get("verdict") == "approved" and findings:
        errors.append("semantic_review_approved_findings_nonempty")

    def check_rows(key: str, id_key: str, expected: set[str], verdicts: set[str]) -> None:
        rows = review.get(key)
        if not isinstance(rows, list):
            errors.append(f"semantic_review_invalid_array:{key}")
            return
        ids: list[str] = []
        for row in rows:
            if not isinstance(row, dict):
                errors.append(f"semantic_review_invalid_row:{key}")
                continue
            row_id = str(row.get(id_key) or "")
            ids.append(row_id)
            if row.get("verdict") not in verdicts:
                errors.append(f"semantic_review_invalid_verdict:{key}")
            if not isinstance(row.get("rationale"), str) or not row["rationale"].strip():
                errors.append(f"semantic_review_rationale_missing:{key}:{row_id}")
        if set(ids) != expected or len(ids) != len(expected):
            errors.append(f"semantic_review_incomplete:{key}")

    if check_accounting:
        check_rows("requirement_reviews", "requirement_id", requirement_ids,
                   {"covered", "other_verification", "deferred", "blocked"})
        check_rows("flow_reviews", "flow_id", flow_ids, {"sound", "blocked"})
        coverage = {str(row.get("requirement_id")): row for row in proposal.get("coverage_table", [])
                    if isinstance(row, dict)}
        for row in review.get("requirement_reviews", []) or []:
            if not isinstance(row, dict) or str(row.get("requirement_id")) not in coverage:
                continue
            expected = coverage[str(row["requirement_id"])]
            for field in ("disposition", "flow_id", "sink_id", "verification_ref", "authority_ref"):
                value = expected.get(field)
                if field == "disposition":
                    value = value or ("flow" if expected.get("flow_id") else "")
                if row.get(field) != value:
                    errors.append(f"semantic_review_echo_mismatch:{row['requirement_id']}:{field}")
    else:
        for key in ("requirement_reviews", "flow_reviews"):
            if not isinstance(review.get(key), list):
                errors.append(f"semantic_review_invalid_array:{key}")
    return sorted(set(errors))


def backfill_review_error_types(state: dict[str, Any]) -> bool:
    """Annotate pre-budget-error logs without changing their historical status."""
    changed = False
    for row in state.get("semantic_review_attempts", []) or []:
        if not isinstance(row, dict) or row.get("error_type") or row.get("status") == "completed":
            continue
        error = str(row.get("error") or "")
        if not error:
            continue
        row["error_type"] = pm.classify_review_error(error)
        changed = True
    return changed


def semantic_review_output_schema(*, state: dict[str, Any] | None = None,
                                 proposal: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return the transport-level JSON schema for an independent review."""
    rationale = {"type": "string", "minLength": 1}
    requirement = {
        "type": "object",
        "additionalProperties": False,
        "required": ["requirement_id", "verdict", "rationale", "disposition",
                     "flow_id", "sink_id", "verification_ref", "authority_ref", "route", "repair_action"],
        "properties": {
            "requirement_id": {"type": "string", "minLength": 1},
            "verdict": {"type": "string", "enum": ["covered", "other_verification", "deferred", "blocked"]},
            "rationale": rationale,
            "disposition": {"type": "string", "enum": ["flow", "other_verification", "deferred"]},
            "flow_id": {"type": ["string", "null"]},
            "sink_id": {"type": ["string", "null"]},
            "verification_ref": {"type": ["string", "null"]},
            "authority_ref": {"type": ["string", "null"]},
            "route": {"type": "string", "minLength": 1},
            "repair_action": {"type": "string", "enum": ["none", "repair_sections", "reassign_route"]},
        },
    }
    flow = {
        "type": "object",
        "additionalProperties": False,
        "required": ["flow_id", "verdict", "rationale"],
        "properties": {
            "flow_id": {"type": "string", "minLength": 1},
            "verdict": {"type": "string", "enum": ["sound", "blocked"]},
            "rationale": rationale,
        },
    }
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["schema_version", "analysis_identity_sha256", "proposal_sha256",
                      "verdict", "findings", "requirement_reviews", "flow_reviews"],
        "properties": {
            "schema_version": {"type": "string", "const": "newrouge.mvg-semantic-review.v1"},
            "analysis_identity_sha256": {"type": "string", "minLength": 1},
            "proposal_sha256": {"type": "string", "minLength": 1},
            "verdict": {"type": "string", "enum": ["approved", "blocked"]},
            "findings": {"type": "array", "items": {"type": "string", "minLength": 1}},
            "requirement_reviews": {"type": "array", "items": requirement},
            "flow_reviews": {"type": "array", "items": flow},
        },
    }
    if state is not None and proposal is not None:
        schema["properties"]["analysis_identity_sha256"]["const"] = state["analysis_identity_sha256"]
        schema["properties"]["proposal_sha256"]["const"] = pm.canonical_sha(proposal)
        rows = [row for row in proposal.get("coverage_table", []) if isinstance(row, dict)]
        if rows:
            bound_rows = []
            for row in rows:
                item = deepcopy(requirement)
                for field in ("requirement_id", "disposition", "route", "flow_id", "sink_id",
                              "verification_ref", "authority_ref"):
                    value = row.get(field)
                    if field == "disposition":
                        value = value or ("flow" if row.get("flow_id") else "")
                    if field == "route":
                        value = row.get("route") or row.get("disposition") or ("flow" if row.get("flow_id") else "")
                    item["properties"][field] = {"type": "null" if value is None else "string",
                                                 "const": value}
                bound_rows.append(item)
            schema["properties"]["requirement_reviews"].update(
                items={"anyOf": bound_rows}, minItems=len(rows), maxItems=len(rows))
        flow_ids = sorted({str(row["id"]) for row in (proposal.get("manifest_candidate") or {}).get("flows", [])
                           if isinstance(row, dict) and row.get("id")})
        if flow_ids:
            flow["properties"]["flow_id"]["enum"] = flow_ids
            schema["properties"]["flow_reviews"].update(minItems=len(flow_ids), maxItems=len(flow_ids))
        else:
            schema["properties"]["flow_reviews"]["maxItems"] = 0
    return schema

EXPORTS = ('_compact_exception_message', 'classify_review_error', 'validate_review_shape', 'backfill_review_error_types', 'semantic_review_output_schema',)
