"""Comparative MVG selection schema, prompt, fallback ranking, and receipt validation."""

from __future__ import annotations

import json
from typing import Any

from _plan_mvg_runtime import pm


def mvg_selection_output_schema(*, incumbent_present: bool) -> dict[str, Any]:
    """Return the strict envelope for comparative MVG candidate selection."""
    labels = ["A", "B", "C"] + (["D"] if incumbent_present else [])
    review = {
        "type": "object",
        "additionalProperties": False,
        "required": ["label", "verdict", "rationale", "rank"],
        "properties": {
            "label": {"type": "string", "enum": labels},
            "verdict": {"type": "string", "const": "viable"},
            "rationale": {"type": "string", "minLength": 1},
            "rank": {"type": "integer", "minimum": 1},
        },
    }
    properties: dict[str, Any] = {
        "schema_version": {"type": "string", "const": pm.MVG_SELECTION_SCHEMA},
        "selected": {"anyOf": [{"type": "string", "enum": labels}, {"type": "null"}]},
        "status": {"type": "string", "const": "selected"},
        "candidate_reviews": {"type": "array", "items": review},
        "tradeoffs": {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1},
        "evidence_refs": {"type": "array", "items": {"type": "string", "minLength": 1}},
        "rationale": {"type": "string", "minLength": 1},
    }
    return {
        "type": "object",
        "required": list(properties),
        "properties": properties,
        "additionalProperties": False,
    }


def mvg_selection_prompt(*, incumbent_present: bool,
                         planning_scope: dict[str, Any] | None) -> str:
    """Build the comparative selector prompt with the frozen scope explicit."""
    scope = planning_scope or {}
    scope_view = {
        key: scope.get(key)
        for key in ("scope_id", "mode", "flow_ids", "requirement_ids", "capability_refs",
                    "task_ids", "test_ids", "excluded_claims")
        if scope.get(key) is not None
    }
    incumbent_note = (
        " Also read D.json, which is the current published MVG incumbent and may be retained."
        if incumbent_present else ""
    )
    return f"""You are the independent MVG proposal evaluator.
Read the prepared analysis-input and anonymous proposal files A.json, B.json, C.json
under this isolated workspace.{incumbent_note}
This run has a frozen manifest planning scope. Only the immutable planning scope is required;
only the immutable planning scope and
coverage-skeleton rows are required for this comparison. Requirements outside that
scope are intentionally excluded by excluded_claims and must not be penalized as
missing coverage. A proposal that widens the scope is blocked; a proposal that
preserves the exact scope and accounts for every scoped row is complete for this run.
Frozen planning scope:
{json.dumps(scope_view, ensure_ascii=False, sort_keys=True)}
Select one complete proposal; never merge proposals. The exact capabilities.v1.json is
the only Capability SSoT. GDD, task views, contracts and tests are auxiliary evidence.
Evaluate in order: Capability membership fidelity, complete in-scope Requirement coverage,
coherent player journeys and handoffs, ownership/test feasibility, and cumulative
baseline preservation. A new candidate is not automatically better than the incumbent.
Return JSON only with schema_version={pm.MVG_SELECTION_SCHEMA!r}, selected={"A|B|C|D|null" if incumbent_present else "A|B|C|null"},
status=selected, candidate_reviews with exactly one viable row for each available label.
Rank every row with a unique integer from 1 through the number of rows; array order is irrelevant.
The selected label must have rank 1. All rows are already admitted and viable; ranking is
comparative preference only and is not a semantic fallback mechanism.
tradeoffs (non-empty), evidence_refs (paths or Requirement IDs), and rationale (non-empty).
"""


def ranked_semantic_fallback_candidates(selection: dict[str, Any],
                                         alias_mapping: dict[str, str], *,
                                         selected: str) -> list[str]:
    """Return ranked viable identities for legacy inspection only.

    The production review path never falls back to a ranked candidate after
    selection; all candidates must be admitted before the selector runs.
    """
    reviews = selection.get("candidate_reviews", [])
    ranked = sorted(
        (row for row in reviews if isinstance(row, dict)
         and row.get("verdict") == "viable"
         and isinstance(row.get("rank"), int) and not isinstance(row.get("rank"), bool)),
        key=lambda row: (row["rank"], str(row.get("label") or "")),
    )
    result: list[str] = []
    for row in ranked:
        label = str(row.get("label") or "")
        candidate = "incumbent" if label == "D" else str(alias_mapping.get(label) or "")
        if (candidate in pm.MVG_CANDIDATE_LABELS or candidate == "incumbent") \
                and candidate != selected and candidate not in result:
            result.append(candidate)
    return result


def validate_mvg_selection(result: dict[str, Any], *, candidate_labels: set[str],
                           incumbent_present: bool,
                           alias_mapping: dict[str, str] | None = None,
                           viable_labels: set[str] | None = None) -> list[str]:
    """Validate comparative selection without judging semantic quality locally."""
    errors: list[str] = []
    allowed = {"A", "B", "C"} | ({"D"} if incumbent_present else set())
    if result.get("schema_version") != pm.MVG_SELECTION_SCHEMA:
        errors.append("mvg_selection_schema_mismatch")
    if result.get("status") != "selected":
        errors.append("mvg_selection_status_invalid")
    selected = result.get("selected")
    if selected is not None and selected not in allowed:
        errors.append("mvg_selection_label_invalid")
    if result.get("status") == "selected" and selected is None:
        errors.append("mvg_selection_missing_winner")
    if result.get("status") != "selected" and selected is not None:
        errors.append("mvg_selection_unexpected_winner")
    reviews = result.get("candidate_reviews")
    expected_labels = {"A", "B", "C"} | ({"D"} if incumbent_present else set())
    if not isinstance(reviews, list):
        errors.append("mvg_selection_reviews_missing")
    else:
        labels: list[str] = []
        for row in reviews:
            if not isinstance(row, dict):
                errors.append("mvg_selection_review_invalid")
                continue
            label = str(row.get("label") or "")
            labels.append(label)
            if label not in expected_labels:
                errors.append(f"mvg_selection_review_unknown:{label}")
            if row.get("verdict") != "viable":
                errors.append(f"mvg_selection_review_verdict_invalid:{label}")
            if not str(row.get("rationale") or "").strip():
                errors.append(f"mvg_selection_review_rationale_missing:{label}")
        # Rank is part of the persisted comparative-selection contract, not an
        # optional presentation hint. It records why an admitted candidate
        # lost without turning rank into a semantic fallback path.
        for row in reviews:
            if not isinstance(row, dict):
                continue
            if type(row.get("rank")) is not int or row["rank"] < 1:
                errors.append(f"mvg_selection_review_rank_invalid:{row.get('label', '')}")
        ranks = [row.get("rank") for row in reviews
                 if isinstance(row, dict) and type(row.get("rank")) is int]
        if sorted(ranks) != list(range(1, len(expected_labels) + 1)):
            errors.append("mvg_selection_review_rank_invalid")
        if set(labels) != expected_labels or len(labels) != len(expected_labels):
            errors.append("mvg_selection_review_incomplete")
        if selected is not None:
            selected_review = next((row for row in reviews
                                    if isinstance(row, dict)
                                    and row.get("label") == selected), None)
            if isinstance(selected_review, dict) and selected_review.get("rank") != 1:
                errors.append("mvg_selection_winner_not_top_ranked")
    if not isinstance(result.get("tradeoffs"), list) or not result.get("tradeoffs"):
        errors.append("mvg_selection_tradeoffs_missing")
    if not isinstance(result.get("evidence_refs"), list):
        errors.append("mvg_selection_evidence_refs_missing")
    if not str(result.get("rationale") or "").strip():
        errors.append("mvg_selection_rationale_missing")
    if candidate_labels and selected in {"A", "B", "C"}:
        available_aliases = alias_mapping or {"A": "candidate-1", "B": "candidate-2", "C": "candidate-3"}
        if available_aliases[selected] not in candidate_labels:
            errors.append(f"mvg_selection_selected_candidate_unavailable:{selected}")
        elif viable_labels is not None and available_aliases[selected] not in viable_labels:
            errors.append(f"mvg_selection_selected_candidate_not_formally_applicable:{selected}")
    if selected == "D" and viable_labels is not None and "incumbent" not in viable_labels:
        errors.append("mvg_selection_selected_incumbent_not_formally_applicable")
    return sorted(set(errors))


def validate_selection_execution_receipt(
    state: dict[str, Any], selection: dict[str, Any], receipt: dict[str, Any], *,
    selection_input_sha256: str, output_sha256: str,
    expected_attempt: int | None = None,
) -> list[str]:
    """Validate the runner and hash binding for one comparative selection output."""
    from _planning_skill_common import validate_runner_description

    errors: list[str] = []
    if not isinstance(receipt, dict):
        return ["selection_receipt_schema_invalid", "selection_receipt_not_object"]
    if receipt.get("schema_version") != "newrouge.mvg-selection-execution-receipt.v1":
        errors.append("selection_receipt_schema_invalid")
    if receipt.get("analysis_identity_sha256") != state.get("analysis_identity_sha256"):
        errors.append("selection_analysis_identity_invalid")
    if expected_attempt is not None and receipt.get("attempt") != expected_attempt:
        errors.append("selection_attempt_identity_invalid")
    if receipt.get("selection_input_sha256") != selection_input_sha256:
        errors.append("selection_input_identity_invalid")
    if receipt.get("output_sha256") != output_sha256:
        errors.append("selection_output_identity_invalid")
    runner_info = receipt.get("runner_info")
    try:
        if not isinstance(runner_info, dict):
            raise ValueError("runner description must be an object")
        validate_runner_description(runner_info)
    except (TypeError, ValueError):
        errors.append("selection_runner_description_invalid")
    runner_receipt = receipt.get("runner_receipt") or {}
    expected_model = str((runner_info or {}).get("model") or "") if isinstance(runner_info, dict) else ""
    actual_model = str(runner_receipt.get("model") or "") if isinstance(runner_receipt, dict) else ""
    model_matches = (
        bool(actual_model)
        and (expected_model.lower() in {"auto", "automatic", "codex-cli-default", "environment-default"}
             or actual_model == expected_model)
    )
    if (not isinstance(runner_receipt, dict)
            or not model_matches
            or runner_receipt.get("model_tools") != []):
        errors.append("selection_runner_identity_invalid")
    if not isinstance(selection, dict) or selection.get("status") != "selected":
        errors.append("selection_result_invalid")
    return sorted(set(errors))

EXPORTS = ('mvg_selection_output_schema', 'mvg_selection_prompt', 'ranked_semantic_fallback_candidates', 'validate_mvg_selection', 'validate_selection_execution_receipt',)
