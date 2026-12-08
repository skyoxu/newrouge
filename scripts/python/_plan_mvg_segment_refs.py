"""Segment prompts, prepared reference lookups, and identity/reference validators."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _segment_allowed_test_ids(request: dict[str, Any],
                              planning_scope: dict[str, Any] | None,
                              section: str) -> list[str] | None:
    """Return the exact frozen test domain for one routed segment."""
    if planning_scope is None or section not in ("flows", "tests"):
        return None
    return sorted({str(value) for value in request.get("test_ids", [])
                   if str(value).strip()})


def segment_prompt(*, section: str, identity: str, requirements: list[str], task_ids: list[int],
                   flow_context: list[dict[str, Any]] | None = None,
                   scope_id: str = "", flow_id_prefix: str = "", test_id_prefix: str = "",
                   allow_exact_flow_id: bool = False,
                   allow_exact_test_id: bool = False) -> str:
    """Build a bounded LLM request for one MVG planning section.

    The model returns only the requested section. Deterministic code owns the
    final proposal envelope and the non-droppable skeleton accounting.
    """
    scope = json.dumps({"requirement_ids": requirements, "task_ids": task_ids,
                        "flow_ids": [str(row.get("id")) for row in (flow_context or [])]}, ensure_ascii=False)
    scope_label = scope_id or "unscoped"
    flow_rule = ("Copy the exact incumbent flow id supplied in this frozen request; do not add a suffix."
                 if allow_exact_flow_id else
                 (f"Every new flow id must start with {flow_id_prefix!r}." if flow_id_prefix
                  else "Use stable lowercase kebab-case flow ids."))
    test_rule = ("Copy the exact incumbent test ids supplied in this frozen request; do not add a prefix or suffix."
                 if allow_exact_test_id else
                 (f"Every new test id must start with {test_id_prefix!r}." if test_id_prefix
                  else "Use stable lowercase kebab-case test ids."))
    return f"""You are producing one bounded section of an MVG integration plan.
Use only the prepared evidence needed for this section and return JSON only, with no markdown, shell commands, or commentary.
The prepared capabilities.v1.json is the exclusive Capability SSoT. Capability IDs and Requirement membership must come from that file only; other evidence may explain behavior but cannot create or reassign a Capability.
schema_version must be {pm.SEGMENT_SCHEMA!r}.
analysis_identity_sha256 must be exactly {identity!r}.
section must be {section!r}.
scope_id must be {scope_label!r}; this request is independent from every other scope.
scope is {scope}.
The section is one patch to a deterministic proposal skeleton. Do not emit the full proposal envelope.
Return only fields needed for this section:
- flows: for section=flows, one or two complete player-journey flow objects for this scope only. Prefer one coherent journey when the evidence supports it; split only when the slice contains distinct observable outcomes. Each flow must include id, outcome, requirement_ids, capability_refs, task_ids, source_paths, handoffs, and test_ids. {flow_rule}
- coverage_table: for section=coverage, rows for the supplied requirements only;
- entrypoints: for section=entrypoints, planned/existing entrypoint rows for the real runtime boundaries in the supplied Capability flow context, with supplied task IDs used only to verify ownership;
- tests: for section=tests, test objects only. Every supplied flow must receive at least one test id, and each test id must be used by exactly one supplied flow. {test_rule}
For coverage rows with disposition=flow, assign flow_id to an actual flow id from the supplied flow context; other_verification and deferred rows must leave flow_id null. The only valid disposition values are exactly flow, other_verification, or deferred; every row needs a non-empty rationale string.
Coverage routing is strict: use only the supplied requirement_ids/task_ids/capability refs. A flow row must have verification_ref, authority_ref, and authority_review set to null; an other_verification row must have flow_id/authority_ref/authority_review null and a sink_id from that Requirement's non_task_sinks; a Requirement with an empty non_task_sinks list cannot use other_verification and must be routed to a flow or a reviewed deferred row; a deferred row must have flow_id/verification_ref null and a reviewed authority_ref/authority_review.
For entrypoints, status is exactly planned or existing_verified; use planned unless the prepared evidence proves a real existing entrypoint. Never use gap, existing, or unlisted. Planned rows require non-empty path, symbol, inputs, state, assertions, and implementation_acceptance.
Task IDs are evidence owners, not runtime API obligations. Never create an entrypoint merely because a Task appears in task_ids, coverage or a legacy handoff. A test or governance task supplies verification/review evidence, not a runtime API. Derive runtime boundaries from the selected Capability journey and prepared implementation/Acceptance evidence; return no row for evidence-only owners. Data-only contracts are not executable entrypoints. Multiple real boundaries may share an owner, and not every owner needs an entrypoint. If the supplied flows have no runtime boundary, entrypoints may be empty.
For tests, kind is exactly dotnet or gdunit, state is exactly planned or implemented, path is a repository-relative Game.Core.Tests/*.cs or Tests.Godot/tests/*.gd path, selector is non-empty, and evidence_level is domain-integration for dotnet or scene-method/engine-input for gdunit. Do not use acceptance, unit, integration, direct, or null for these fields.
For section=tests, this request is for exactly one flow: the sole value in flow_scope_ids. Never emit a test for another flow, even if its Task or test file appears in the evidence context. In a frozen request, use only the exact test IDs listed for this flow; never copy a test ID from another flow or invent a replacement. If the flow has no prepared test evidence, return an empty tests array and let deterministic coverage report the missing evidence.
For flows, every handoff must be an object with integer producer_task, consumer_task, and owner_task, a real non-empty contract_ref from available_contract_paths, non-empty behavior, and a non-empty test_ids array.
Do not use task IDs, flow IDs, or test IDs from another scope. For section=flows, every new flow id must start with the requested scope_id plus '-', while a frozen request must copy the exact incumbent flow ID. For coverage/tests, route only to the supplied flow context. Every flow task and every handoff role must be in this request's task_ids.
The required bounded context is included inline in this prompt. Do not call shell/tools or scan files.
For section=tests, the inline context includes the prepared test refs; do not load full task views.
For entrypoints and tests, use only the specific prepared references named by that context. Do not scan unrelated files.
Do not invent repository paths, contracts, tasks, or capabilities. Use prepared evidence only.
For source_paths and contract_ref, use only paths listed in the inline available_*_paths arrays. If a required real object is not listed, report a gap instead of inventing a path.
"""


def _prepared_reference(prepared: Path, value: str) -> Path | None:
    try:
        normalized = str(value or "").replace("\\", "/")
        if not normalized or normalized.startswith("/") or ":" in normalized or ".." in Path(normalized).parts:
            return None
        for prefix in ("references", "sources"):
            candidate = prepared / prefix / normalized
            if candidate.is_file():
                return candidate
    except (OSError, ValueError):
        return None
    return None


def validate_segment_references(value: dict[str, Any], *, section: str, prepared: Path,
                                available_source_paths: list[str],
                                available_contract_paths: list[str],
                                available_test_paths: list[str] | None = None) -> list[str]:
    """Reject references that are not present in the immutable prepared bundle."""
    errors: list[str] = []
    source_paths = {str(path).replace("\\", "/") for path in available_source_paths}
    contract_paths = {str(path).replace("\\", "/") for path in available_contract_paths}
    test_paths = {str(path).replace("\\", "/") for path in (available_test_paths or [])}
    for review in value.get("change_reviews", []) if isinstance(value.get("change_reviews"), list) else []:
        if not isinstance(review, dict):
            continue
        authority = str(review.get("authority_ref") or "").split("#", 1)[0].replace("\\", "/")
        if not authority or pm._prepared_reference(prepared, authority) is None:
            errors.append(f"segment_change_review_authority_unprepared:{review.get('id', '')}")
    rows = value.get({"flows": "flows", "coverage": "coverage_table",
                      "entrypoints": "entrypoints", "tests": "tests"}.get(section, ""), [])
    if not isinstance(rows, list):
        return errors
    for row in rows:
        if not isinstance(row, dict):
            continue
        if section == "flows":
            for source in row.get("source_paths", []):
                normalized = str(source).replace("\\", "/")
                if normalized not in source_paths or pm._prepared_reference(prepared, normalized) is None:
                    errors.append(f"segment_flow_source_unprepared:{normalized}")
            for handoff in row.get("handoffs", []):
                if not isinstance(handoff, dict):
                    continue
                contract = str(handoff.get("contract_ref") or "").replace("\\", "/")
                if contract not in contract_paths or pm._prepared_reference(prepared, contract) is None:
                    errors.append("segment_handoff_contract_unprepared")
        elif section == "entrypoints" and row.get("status") == "existing_verified":
            path = str(row.get("path") or "").replace("\\", "/")
            target = pm._prepared_reference(prepared, path)
            if target is None:
                errors.append("segment_entrypoint_existing_unprepared")
                continue
            symbol = str(row.get("symbol") or "").strip()
            try:
                text = target.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                text = ""
            if not symbol or symbol.split(".")[-1] not in text:
                errors.append("segment_entrypoint_existing_symbol_missing")
        elif section == "tests":
            path = str(row.get("path") or "").replace("\\", "/")
            if row.get("state") == "implemented" and (path not in test_paths
                    or pm._prepared_reference(prepared, path) is None):
                errors.append("segment_test_implemented_unprepared")
        elif section == "coverage":
            if row.get("disposition") == "other_verification":
                verification = str(row.get("verification_ref") or "").split("#", 1)[0].replace("\\", "/")
                if not verification or pm._prepared_reference(prepared, verification) is None:
                    errors.append("segment_coverage_verification_unprepared")
            elif row.get("disposition") == "deferred":
                authority = str(row.get("authority_ref") or "").split("#", 1)[0].replace("\\", "/")
                if not authority or pm._prepared_reference(prepared, authority) is None:
                    errors.append(
                        f"segment_coverage_authority_unprepared:{row.get('requirement_id', '')}"
                    )
    return errors


def validate_segment_identity(value: dict[str, Any], *, section: str, identity: str,
                             scope_id: str | None = None) -> list[str]:
    errors: list[str] = []
    payload_key = {"flows": "flows", "coverage": "coverage_table",
                   "entrypoints": "entrypoints", "tests": "tests"}.get(section)
    if payload_key is None:
        errors.append("segment_section_unknown")
    if value.get("schema_version") != pm.SEGMENT_SCHEMA:
        errors.append("segment_schema_mismatch")
    if value.get("analysis_identity_sha256") != identity:
        errors.append("segment_analysis_identity_mismatch")
    if value.get("section") != section:
        errors.append("segment_section_mismatch")
    if scope_id is not None and value.get("scope_id") != scope_id:
        errors.append("segment_scope_mismatch")
    if payload_key is not None and not isinstance(value.get(payload_key), list):
        errors.append(f"segment_{payload_key}_missing")
    rows = value.get(payload_key) if payload_key is not None else []
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                errors.append(f"segment_{section}_item_invalid")
                continue
            if section == "coverage":
                disposition = row.get("disposition")
                if disposition not in {"flow", "other_verification", "deferred"}:
                    errors.append("segment_disposition_invalid")
                if not isinstance(row.get("rationale"), str) or not row.get("rationale", "").strip():
                    errors.append("segment_coverage_rationale_missing")
            elif section == "flows":
                handoffs = row.get("handoffs")
                if not isinstance(handoffs, list) or not handoffs:
                    errors.append("segment_flow_handoffs_missing")
                for handoff in handoffs if isinstance(handoffs, list) else []:
                    if not isinstance(handoff, dict):
                        errors.append("segment_flow_handoff_invalid")
                        continue
                    for field in ("producer_task", "consumer_task", "owner_task"):
                        if type(handoff.get(field)) is not int:
                            errors.append(f"segment_handoff_{field}_invalid")
                    if not isinstance(handoff.get("contract_ref"), str) or not handoff.get("contract_ref", "").strip():
                        errors.append("segment_handoff_contract_ref_missing")
                    if not isinstance(handoff.get("behavior"), str) or not handoff.get("behavior", "").strip():
                        errors.append("segment_handoff_behavior_missing")
                    if not isinstance(handoff.get("test_ids"), list) or not handoff.get("test_ids"):
                        errors.append("segment_handoff_test_ids_missing")
            elif section == "entrypoints":
                status = row.get("status")
                if status not in {"planned", "existing_verified"}:
                    errors.append("segment_entrypoint_status_invalid")
                if status == "planned":
                    for field in ("inputs", "state", "assertions", "implementation_acceptance"):
                        if row.get(field) in (None, "", []):
                            errors.append(f"segment_entrypoint_{field}_missing")
            elif section == "tests":
                kind = row.get("kind")
                state = row.get("state")
                evidence = row.get("evidence_level")
                expected = {"dotnet": {"domain-integration"},
                            "gdunit": {"scene-method", "engine-input"}}
                if kind not in expected:
                    errors.append("segment_test_kind_invalid")
                elif evidence not in expected[kind]:
                    errors.append("segment_test_evidence_invalid")
                if state not in {"planned", "implemented"}:
                    errors.append("segment_test_state_invalid")
                if not isinstance(row.get("path"), str) or not row.get("path", "").strip():
                    errors.append("segment_test_path_missing")
                if not isinstance(row.get("selector"), str) or not row.get("selector", "").strip():
                    errors.append("segment_test_selector_missing")
    return errors

EXPORTS = ('_segment_allowed_test_ids', 'segment_prompt', '_prepared_reference', 'validate_segment_references', 'validate_segment_identity',)
