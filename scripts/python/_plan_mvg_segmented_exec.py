"""Per-request prompt building, execution, and validation for segmented MVG generation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _filter_flow_context(request: dict[str, Any], flow_context: list[dict[str, Any]]) -> list[dict[str, Any]]:
    section = request["section"]
    if section not in {"tests", "entrypoints"} or not request.get("flow_scope_ids"):
        return flow_context
    return [
        row for row in flow_context
        if isinstance(row, dict)
        and any(
            str(row.get("id", "")) == scope_id
            or (not request.get("allow_exact_flow_id") and str(row.get("id", "")).startswith(scope_id + "-"))
            for scope_id in request["flow_scope_ids"]
        )
    ]


def _append_flow_evidence_context(
    section_prompt_text: str,
    request: dict[str, Any],
    ctx: dict[str, Any],
) -> tuple[str, list[str]]:
    scoped_tasks = request["task_ids"]
    prepared: Path = ctx["prepared"]
    scoped_refs = {
        str(v)
        for row in ctx["all_task_views"]
        if int(row.get("taskmaster_id", -1)) in set(scoped_tasks)
        for v in pm._list_field(row, "contractRefs") if str(v).strip()
    }
    incumbent_contracts = [
        str(v)
        for handoff in (request.get("incumbent_flow") or {}).get("handoffs", [])
        for v in [handoff.get("contract_ref"), *(handoff.get("contract_refs") or [])]
        if v
    ]
    section_contract_paths = pm._contract_candidates(scoped_refs, ctx["contract_paths"], required_paths=incumbent_contracts)
    section_prompt_text += "\nInline bounded evidence context:\n" + json.dumps({
        "requirements": request["requirements"],
        "capabilities": request.get("capabilities", []),
        "task_views": [row for row in ctx["all_task_views"] if int(row.get("taskmaster_id", -1)) in set(scoped_tasks)],
        "available_source_paths": ctx["source_paths"],
        "available_contract_paths": section_contract_paths,
        "declared_contract_refs": sorted(scoped_refs),
    }, ensure_ascii=False)
    if request.get("incumbent_flow") is not None:
        authority_paths = [p for p in ctx["prepared_reference_paths"] if Path(p).suffix.lower() in (".md", ".txt")]
        excerpt_limit = min(6000, 24000 // max(1, len(authority_paths)))
        section_prompt_text += "\nCumulative change authority context:\n" + json.dumps({
            "incumbent_flow": request["incumbent_flow"],
            "available_reference_paths": ctx["prepared_reference_paths"],
            "authority_evidence": [
                {"path": p, "sha256": pm.file_sha(pm._prepared_reference(prepared, p)),
                 "excerpt": pm._review_excerpt(pm._prepared_reference(prepared, p), excerpt_limit)[0]}
                for p in authority_paths
            ],
        }, ensure_ascii=False) + (
            "\nReturn change_reviews alongside flows. Return [] when outcome, requirement_ids and "
            "capability_refs and handoffs are unchanged. Any change to these fields requires a review row for this "
            "exact incumbent flow id, with reason, a prepared specification authority_ref (optional "
            "anchor), and authority_review={status:reviewed,rationale:<specific source-backed reason>}. "
            "Preserve outcome wording when behavior is unchanged. Do not invent authorization; if "
            "the prepared specification does not support a change, preserve the incumbent semantic "
            "fields. This proposal justification is still subject to independent semantic admission."
        )
    return section_prompt_text, section_contract_paths


def _append_section_evidence_context(
    section_prompt_text: str,
    request: dict[str, Any],
    ctx: dict[str, Any],
    prompt_flow_context: list[dict[str, Any]],
) -> tuple[str, list[str]]:
    section = request["section"]
    if section == "flows":
        return _append_flow_evidence_context(section_prompt_text, request, ctx)
    scoped_tasks = request["task_ids"]
    prepared: Path = ctx["prepared"]
    if section == "coverage":
        section_prompt_text += "\nInline bounded evidence context:\n" + json.dumps({
            "requirements": request["requirements"],
            "capabilities": [{k: row.get(k) for k in ("capability_id", "title", "requirement_ids")} for row in request.get("capabilities", [])],
            "available_reference_paths": ctx["prepared_reference_paths"],
        }, ensure_ascii=False)
    elif section == "entrypoints":
        section_prompt_text += "\nInline bounded evidence context:\n" + json.dumps({
            "capabilities": request.get("capabilities", []),
            "task_master": [row for row in ctx["model_context"].get("task_master", []) if int(row.get("id", -1)) in set(scoped_tasks)],
            "task_views": [row for row in ctx["all_task_views"] if int(row.get("taskmaster_id", -1)) in set(scoped_tasks)],
            "available_source_paths": ctx["source_paths"],
        }, ensure_ascii=False)
    elif section == "tests":
        frozen_manifest = ctx["frozen_manifest"]
        section_prompt_text += "\nInline bounded evidence context:\n" + json.dumps({
            "task_views": [row for row in ctx["all_test_views"] if int(row.get("taskmaster_id", -1)) in set(scoped_tasks)],
            "available_test_paths": ctx["available_test_paths"],
            "baseline_tests": [row for row in frozen_manifest.get("tests", []) if row.get("id") in request.get("test_ids", [])],
            "baseline_test_evidence": [
                {"path": row["path"], "excerpt": pm._review_excerpt(pm._prepared_reference(prepared, row["path"]), 3000)[0]}
                for row in frozen_manifest.get("tests", [])
                if row.get("id") in request.get("test_ids", [])
                and pm._prepared_reference(prepared, str(row.get("path") or "")) is not None
            ],
        }, ensure_ascii=False)
        if request.get("allow_planned_verification"):
            req_ctx = ctx["requirement_context"]
            section_prompt_text += (
                "\nAdditive verification is allowed inside this exact journey. Baseline implemented tests "
                "are retained unchanged by the host; return an empty array if no new verification is needed. "
                "For missing behavior coverage, return concrete planned tests with id verify-<flow_id>-<name>, "
                "that exact flow_id, a real owner_task from this flow, a nonempty subset of its requirement_ids, "
                "and zero-based handoff_indexes identifying the exact boundaries tested. Supply concrete inputs, "
                "assertions and implementation_acceptance. New paths may be not-yet-created files under the "
                "normal test directories. These rows remain planned; never relabel a baseline implemented test "
                "or pretend a fixture verifies a branch it does not exercise. The full Requirement statement "
                "may require additional cases beyond the old tests.\n"
                + json.dumps({
                    "requirements": [
                        req_ctx[rid] for flow in prompt_flow_context
                        for rid in flow.get("requirement_ids", []) if rid in req_ctx
                    ]
                }, ensure_ascii=False)
            )
    return section_prompt_text, ctx["contract_paths"]


def _append_section_repair_context(
    section_prompt_text: str,
    request: dict[str, Any],
    ctx: dict[str, Any],
    prompt_flow_context: list[dict[str, Any]],
) -> str:
    section = request["section"]
    payload_key = {"flows": "flows", "coverage": "coverage_table", "entrypoints": "entrypoints", "tests": "tests"}[section]
    prior = ctx["base_proposal"] or {}
    rows = prior.get("manifest_candidate", {}).get(payload_key, []) if section == "flows" else prior.get(payload_key, [])
    if section == "coverage":
        rows = [row for row in rows if row.get("requirement_id") in request["requirement_ids"]]
    elif section == "flows":
        rows = [
            row for row in rows
            if str(row.get("id", "")) == request["scope_id"] or str(row.get("id", "")).startswith(request["scope_id"] + "-")
        ]
    elif section == "entrypoints":
        rows = [row for row in rows if row.get("owner_task") in request["task_ids"]]
    elif section == "tests":
        ids = {str(row.get("id")) for row in prompt_flow_context}
        rows = [row for row in rows if row.get("flow_id") in ids or row.get("id") in request.get("test_ids", [])]
    return section_prompt_text + "\nFocused candidate hard-issue repair:\n" + json.dumps({
        "issue": ctx["repair_issue"],
        "current_section": rows,
        "proposal_sha256": pm.canonical_sha(prior),
        "instruction": "Echo proposal_sha256. Repair only the named row/fields and preserve other rows exactly. Return the complete routed section. Do not invent reviewed authority or weaken coverage.",
    }, ensure_ascii=False)


def _build_section_prompt(
    index: int,
    request: dict[str, Any],
    flow_context: list[dict[str, Any]],
    ctx: dict[str, Any],
) -> tuple[str, list[str], list[dict[str, Any]]]:
    section = request["section"]
    planning_scope = ctx["planning_scope"]
    prompt_flow_context = _filter_flow_context(request, flow_context)
    flow_prefix = ("" if planning_scope is not None else f"{request['scope_id']}-") if section == "flows" else ""
    test_prefix = f"{request['scope_id']}-" if section == "tests" and planning_scope is None else ""
    text = pm.segment_prompt(
        section=section, identity=ctx["identity"],
        requirements=request["requirement_ids"], task_ids=request["task_ids"],
        flow_context=prompt_flow_context, scope_id=request["scope_id"],
        flow_id_prefix=flow_prefix, test_id_prefix=test_prefix,
        allow_exact_flow_id=bool(section == "flows"),
        allow_exact_test_id=bool(planning_scope is not None and section == "tests"),
    )
    if planning_scope is not None:
        text += (
            "\nThis is a frozen existing-manifest scope. Do not add obligations outside it. "
            "Preserve these baseline flow/test IDs and use only these Requirement, Task and source IDs. "
            "Tests may add the separately schema-authorized planned verification extension within the same journey:\n"
            + json.dumps({
                "flow_ids": (
                    [request["scope_id"]] if section == "flows"
                    else request.get("flow_scope_ids", []) if section == "tests"
                    else planning_scope.get("flow_ids", [])
                ),
                "requirement_ids": planning_scope.get("requirement_ids", []),
                "task_ids": planning_scope.get("task_ids", []),
                "test_ids": request.get("test_ids", []) if section in ("flows", "tests") else planning_scope.get("test_ids", []),
                "source_paths": planning_scope.get("source_paths", []),
                "contract_refs": planning_scope.get("contract_refs", []),
                "test_paths": planning_scope.get("test_paths", []),
            }, ensure_ascii=False)
        )
        if section in ("coverage", "tests"):
            text += (
                "\nFor this frozen scope, every flow_id must be copied exactly from the listed "
                "existing flow_ids. Never prefix or rename an existing flow ID; only test IDs "
                "may use the segment prefix.\n"
            )
    if flow_context:
        selected_rows = flow_context
        if request.get("flow_scope_ids"):
            selected_rows = [
                row for row in flow_context
                if any(
                    str(row.get("id", "")) == sid or str(row.get("id", "")).startswith(sid + "-")
                    for sid in request["flow_scope_ids"]
                )
            ]
        text += "\nUse these already prepared flow objects as the only flow context:\n" + json.dumps(
            pm._flow_summaries(selected_rows), ensure_ascii=False,
        )
    text, section_contract_paths = _append_section_evidence_context(text, request, ctx, prompt_flow_context)
    if ctx["needs_repair"](index, request):
        text = _append_section_repair_context(text, request, ctx, prompt_flow_context)
    return text, section_contract_paths, prompt_flow_context


def _validate_section_response(
    index: int,
    request: dict[str, Any],
    parsed: Any,
    flow_context: list[dict[str, Any]],
    ctx: dict[str, Any],
) -> dict[str, Any]:
    section = request["section"]
    if not isinstance(parsed, dict):
        raise ValueError(f"MVG segment {section} must be a JSON object")
    errors = pm.validate_segment_identity(parsed, section=section, identity=ctx["identity"], scope_id=request["scope_id"])
    errors.extend(pm.validate_segment_routing(parsed, section=section, request=request, flow_context=flow_context))
    errors.extend(pm.validate_segment_references(
        parsed, section=section, prepared=ctx["prepared"],
        available_source_paths=ctx["source_paths"],
        available_contract_paths=ctx["contract_paths"],
        available_test_paths=ctx["available_test_paths"],
    ))
    if ctx["needs_repair"](index, request) and ctx["base_proposal"] is not None:
        tentative = pm.merge_planning_segments(ctx["base_proposal"], [parsed])
        if not ctx["repair_rid"]:
            errors.extend(pm.atomic_repair_errors(
                ctx["base_proposal"], tentative, ctx["repair_issue"] or {}, parsed.get("proposal_sha256", ""),
            ))
    if section == "coverage":
        for row in parsed.get("coverage_table", []):
            expected = ctx["routing_by_requirement"].get(str(row.get("requirement_id")), {})
            if row.get("disposition") != expected.get("disposition"):
                errors.append("segment_coverage_disposition_route_mismatch")
            if row.get("disposition") == "flow" and row.get("flow_id") != str(expected.get("flow_id") or ""):
                errors.append("segment_coverage_whole_route_mismatch")
    if errors:
        raise ValueError(f"MVG segment {section} identity invalid: {'; '.join(errors)}")
    return parsed


def _execute_segment_request(
    index: int,
    request: dict[str, Any],
    flow_context: list[dict[str, Any]],
    ctx: dict[str, Any],
) -> tuple[int, dict[str, Any], dict[str, Any]]:
    section = request["section"]
    planning_scope = ctx["planning_scope"]
    section_prompt_text, section_contract_paths, prompt_flow_context = _build_section_prompt(index, request, flow_context, ctx)
    output_name = f"segments/{index:03d}-{section}.json"
    last_error = ""
    for retry in range(1, 2 if ctx["repair_issue"] else 4):
        try:
            if last_error:
                prior_issues = pm.segment_route_validation_issues(last_error)
                if prior_issues and pm.reserve_issue_repair(ctx["run_dir"], prior_issues[0]) is None:
                    raise pm.MVGSegmentRoutingError(last_error, prior_issues)
            allowed_flow_ids = (
                [request["scope_id"]] if section == "flows"
                else [str(row["id"]) for row in prompt_flow_context] if section in {"tests", "coverage", "entrypoints"}
                else None
            )
            schema = pm.segment_output_schema(
                section=section, identity=ctx["identity"], scope_id=request["scope_id"],
                available_source_paths=ctx["source_paths"], available_contract_paths=section_contract_paths,
                allowed_flow_ids=allowed_flow_ids,
                allowed_test_ids=(
                    pm._segment_allowed_test_ids(request, planning_scope, section)
                    if planning_scope is not None and section in ("flows", "tests") else None
                ),
                allowed_test_paths=planning_scope.get("test_paths", []) if planning_scope is not None and section == "tests" else None,
                available_reference_paths=(
                    ctx["prepared_reference_paths"] if section == "coverage" or request.get("incumbent_flow") is not None else None
                ),
                allowed_change_ids=[str(request["incumbent_flow"]["id"])] if request.get("incumbent_flow") is not None else None,
                allowed_requirement_ids=request["requirement_ids"] if section in {"flows", "coverage"} else None,
                allow_planned_verification=bool(request.get("allow_planned_verification")),
                proposal_sha256=pm.canonical_sha(ctx["base_proposal"] or {}) if ctx["needs_repair"](index, request) else None,
            )
            output, receipt = ctx["invoke"](
                section_prompt_text, ctx["attempt"], output_name=output_name,
                output_schema_path=ctx["workspace"] / "segment-schemas" / f"{index:03d}-{section}.json",
                output_schema=schema,
            )
            parsed = _validate_section_response(index, request, json.loads(output.read_text(encoding="utf-8")), flow_context, ctx)
            return index, parsed, {"section": section, "index": index, "retry": retry, "receipt": receipt}
        except (json.JSONDecodeError, OSError, RuntimeError, TimeoutError, ValueError) as exc:
            if isinstance(exc, (pm.MVGGenerationStoppedError, pm.MVGSegmentRoutingError)):
                raise
            last_error = str(exc)
            section_prompt_text += (
                "\nThe previous response failed deterministic routing/schema validation. "
                f"Exact errors: {last_error}. Correct every listed route or schema error "
                "in this retry; do not return a bare section payload or reuse a flow with "
                "a mismatched Requirement, Capability, or owner Task."
            )
    route_issues = pm.segment_route_validation_issues(last_error)
    if route_issues:
        raise pm.MVGSegmentRoutingError(last_error or f"MVG segment {section} failed after retries", route_issues)
    raise ValueError(last_error or f"MVG segment {section} failed after retries")


EXPORTS = ()
