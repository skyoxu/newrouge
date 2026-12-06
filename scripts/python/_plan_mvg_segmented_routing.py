"""Candidate whole-route setup, focused route repair, and flow-scope remapping for segmented MVG generation."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _remap_frozen_flow_scopes(
    run_dir: Path,
    flow_scopes: list[dict[str, Any]],
    planning_scope: dict[str, Any],
    task_views: list[dict[str, Any]],
    capabilities: dict[str, Any],
    task_ids: list[int],
) -> list[dict[str, Any]]:
    existing_manifest = pm.load_json(run_dir / "analysis-input/existing-manifest.json", {})
    existing_flows = {
        str(row.get("id")): row for row in existing_manifest.get("flows", []) if isinstance(row, dict)
    }
    remapped: list[dict[str, Any]] = []
    for flow_id in planning_scope["flow_ids"]:
        baseline = existing_flows.get(flow_id, {})
        requirement_set = {str(v) for v in baseline.get("requirement_ids", []) if str(v).strip()}
        baseline_tasks = {int(v) for v in baseline.get("task_ids", []) if type(v) is int}
        selected = [
            scope for scope in flow_scopes
            if (
                requirement_set.intersection(scope.get("requirement_ids", []))
                if requirement_set
                else baseline_tasks.intersection(set(scope.get("task_ids", [])))
            )
        ]
        if not selected and requirement_set:
            selected = [scope for scope in flow_scopes if requirement_set.intersection(scope.get("requirement_ids", []))]
        evidence_requirements = (
            requirement_set
            if requirement_set
            else {
                str(rid)
                for view in task_views
                if view.get("taskmaster_id") in baseline_tasks
                for rid in pm._list_field(view, "semantic_refs")
            }
        )
        requirements = [
            row for scope in selected for row in scope.get("requirements", [])
            if str(row.get("requirement_id")) in evidence_requirements
        ]
        requirement_ids = list(dict.fromkeys(row.get("requirement_id") for row in requirements)) or sorted(requirement_set)
        selected_cap_ids = {
            cap.get("capability_id") for scope in selected for cap in scope.get("capabilities", [])
        }
        remapped.append({
            "scope_id": flow_id,
            "requirements": requirements,
            "requirement_ids": requirement_ids,
            "task_ids": sorted(set(baseline.get("task_ids", [])) & set(task_ids)),
            "capabilities": [
                row for row in capabilities.get("capabilities", [])
                if row.get("capability_id") in selected_cap_ids
            ],
        })
    return remapped


def _eligible_repair_flows(
    prepared: Path,
    repair_rid: str,
    planning_scope: dict[str, Any] | None,
    task_views: list[dict[str, Any]],
    task_ids: list[int],
    capability_members: dict[str, list[str]],
) -> set[str] | None:
    if planning_scope is None:
        return None
    existing_flows = {
        str(row.get("id")): row
        for row in pm.load_json(prepared / "existing-manifest.json", {}).get("flows", [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }
    requirement_tasks = {
        int(view["taskmaster_id"])
        for view in task_views
        if str(view.get("taskmaster_id") or "").isdigit()
        and int(view["taskmaster_id"]) in set(task_ids)
        and repair_rid in {
            str(v)
            for v in (
                view.get("semantic_refs")
                if isinstance(view.get("semantic_refs"), list)
                else pm._list_field(view, "requirement_ids")
            )
        }
    }
    requirement_capabilities = set(capability_members.get(repair_rid, []))
    eligible: set[str] = set()
    for candidate_flow_id, candidate_flow in existing_flows.items():
        flow_tasks = {int(v) for v in candidate_flow.get("task_ids", []) if type(v) is int}
        flow_caps = {str(v) for v in candidate_flow.get("capability_refs", []) if str(v).strip()}
        if requirement_tasks.intersection(flow_tasks) and requirement_capabilities.intersection(flow_caps):
            eligible.add(candidate_flow_id)
    return eligible


def _prepare_routing_repair_scope(
    prepared: Path,
    routing: dict[str, Any] | None,
    permitted: dict[str, set[str] | None],
    *,
    repair_rid: str,
    planning_scope: dict[str, Any] | None,
    task_views: list[dict[str, Any]],
    task_ids: list[int],
    capability_members: dict[str, list[str]],
) -> tuple[dict[str, set[str] | None], Any, str]:
    prior_target = (
        next((row for row in routing.get("routes", []) if row.get("requirement_id") == repair_rid), None)
        if isinstance(routing, dict) else None
    )
    if prior_target is None:
        raise pm.MVGSegmentRoutingError(
            "routing_repair_target_missing:" + repair_rid,
            [{"code": "routing_repair_target_missing:" + repair_rid, "path": "routing"}],
        )
    current_flow = prior_target.get("flow_id")
    eligible = _eligible_repair_flows(prepared, repair_rid, planning_scope, task_views, task_ids, capability_members)
    if not eligible:
        raise pm.MVGSegmentRoutingError(
            "routing_repair_no_evidence:" + repair_rid,
            [{"code": "routing_repair_no_evidence:" + repair_rid, "path": "routing"}],
        )
    if current_flow:
        eligible.discard(str(current_flow))
    if not eligible:
        raise pm.MVGSegmentRoutingError(
            "routing_repair_no_alternative:" + repair_rid,
            [{"code": "routing_repair_no_alternative:" + repair_rid, "path": "routing"}],
        )
    route_permitted: dict[str, set[str] | None] = {}
    for rid in permitted:
        old_row = next((row for row in routing.get("routes", []) if row.get("requirement_id") == rid), None)
        if old_row is None:
            raise pm.MVGSegmentRoutingError(
                "routing_repair_target_missing:" + rid,
                [{"code": "routing_repair_target_missing:" + rid, "path": "routing"}],
            )
        route_permitted[rid] = (
            eligible
            if rid == repair_rid
            else ({str(old_row.get("flow_id"))} if old_row.get("disposition") == "flow" else set())
        )
    permitted[repair_rid] = set(eligible) | {str(current_flow)}
    extra_prompt = (
        "\nFocused semantic routing repair. Only this Requirement may change route; every other "
        "route row must be copied exactly. Select one different flow from the evidence-bound "
        "alternatives or fail closed.\n"
        + json.dumps({
            "target_requirement_id": repair_rid,
            "current_route": prior_target,
            "eligible_alternative_flow_ids": sorted(eligible),
            "all_current_routes": routing.get("routes", []),
        }, ensure_ascii=False)
    )
    return route_permitted, current_flow, extra_prompt


def _invoke_routing_retries(
    invoke: Any,
    run_dir: Path,
    workspace: Path,
    prepared: Path,
    *,
    attempt: int,
    identity: str,
    routing_prompt: str,
    route_permitted: dict[str, set[str] | None],
    requirement_context: dict[str, dict[str, Any]],
    incumbent_routing: dict[str, Any] | None,
    repair_issue: dict[str, Any] | None,
    repair_rid: str,
    current_flow: Any,
    receipts: list[dict[str, Any]],
) -> dict[str, Any]:
    route_error = ""
    route_issues: list[dict[str, str]] = []
    routing: dict[str, Any] = {}
    for retry in range(1, 2 if repair_issue else 4):
        if route_error and pm.reserve_issue_repair(run_dir, route_issues[0]) is None:
            raise pm.MVGSegmentRoutingError(route_error, route_issues)
        try:
            route_output, route_receipt = invoke(
                routing_prompt + ("\nCorrect routing errors: " + route_error if route_error else ""),
                attempt,
                output_name=f"segments/000-routing-{retry}.json",
                output_schema_path=workspace / "segment-schemas/routing.json",
                output_schema=pm.candidate_routing_schema(identity, route_permitted),
            )
            routing = pm.load_json(route_output, {})
            route_errors = pm.validate_candidate_routing(
                routing.get("routes", []), route_permitted, requirement_context, prepared,
            )
            if repair_rid and not route_errors:
                changed_route = next((row for row in routing.get("routes", []) if row.get("requirement_id") == repair_rid), None)
                if not changed_route or changed_route.get("disposition") != "flow" or changed_route.get("flow_id") == current_flow:
                    route_errors.append("routing_repair_target_not_reassigned:" + repair_rid)
                incumbent_routes = {
                    str(row.get("requirement_id")): row
                    for row in (incumbent_routing or {}).get("routes", []) if isinstance(row, dict)
                }
                changed_routes = {
                    str(row.get("requirement_id")): row
                    for row in routing.get("routes", []) if isinstance(row, dict)
                }
                if any(changed_routes.get(rid) != row for rid, row in incumbent_routes.items() if rid != repair_rid):
                    route_errors.append("routing_repair_unrelated_route_changed")
            receipts.append({"section": "routing", "retry": retry, "receipt": route_receipt})
        except (ValueError, json.JSONDecodeError) as exc:
            if isinstance(exc, pm.MVGGenerationStoppedError):
                raise
            route_errors = ["routing_schema_invalid:" + str(exc)]
        if not route_errors:
            return routing
        route_error = ";".join(route_errors)
        route_issues = [{"code": value, "path": "routing"} for value in route_errors]
    raise pm.MVGSegmentRoutingError(route_error, route_issues)


def _build_routing_prompt(
    prepared: Path,
    requirement_context: dict[str, dict[str, Any]],
    permitted: dict[str, set[str] | None],
    capabilities: dict[str, Any],
    task_views: list[dict[str, Any]],
) -> str:
    return (
        "Assign whole-candidate Requirement coverage before designing sections. Return routing JSON only. "
        "The selected Capability file is the sole Capability authority. Shared context never claims coverage. "
        "Choose exactly one route per Requirement. Frozen manifests use only eligible flow IDs; new manifests "
        "name journeys with routing- lowercase kebab-case IDs. A journey may combine several Capabilities, "
        "and one Capability may participate in several journeys. Task owners supply "
        "evidence, not semantic conclusions. Prefer source_gap when no legitimate runtime journey, declared "
        "non_task_sink with prepared verification, or specification-backed deferral exists. Never invent "
        "a sink or deferral. Runtime route membership will bind every downstream flow/coverage section.\n"
        + json.dumps({
            "requirements": requirement_context,
            "permitted_flow_scopes": {
                rid: (sorted(ids) if ids is not None else "model-owned-routing-prefix") for rid, ids in permitted.items()
            },
            "capabilities": capabilities,
            "incumbent_flows": pm.load_json(prepared / "existing-manifest.json", {}).get("flows", []),
            "task_views": task_views,
            "available_reference_paths": sorted(
                path.relative_to(prepared / family).as_posix()
                for family in ("sources", "references")
                for path in (prepared / family).rglob("*") if path.is_file()
            ),
        }, ensure_ascii=False)
    )


def _resolve_candidate_routing(
    invoke: Any,
    run_dir: Path,
    workspace: Path,
    prepared: Path,
    *,
    attempt: int,
    identity: str,
    flow_scopes: list[dict[str, Any]],
    requirement_context: dict[str, dict[str, Any]],
    capability_members: dict[str, list[str]],
    capabilities: dict[str, Any],
    task_views: list[dict[str, Any]],
    task_ids: list[int],
    base_proposal: dict[str, Any] | None,
    planning_scope: dict[str, Any] | None,
    repair_issue: dict[str, Any] | None,
    receipts: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any] | None, str]:
    permitted: dict[str, set[str] | None] = (
        {rid: (None if capability_members.get(rid) else set()) for rid in requirement_context}
        if planning_scope is None
        else {rid: {s["scope_id"] for s in flow_scopes if rid in s.get("requirement_ids", [])} for rid in requirement_context}
    )
    route_path, pending_route_path = run_dir / "candidate-routing.json", run_dir / "candidate-routing.pending.json"
    repair_code = str((repair_issue or {}).get("code") or "")
    repair_rid = pm.requirement_route_repair_id(repair_issue or {})
    routing_issue = repair_code.startswith("routing_") or bool(repair_rid)
    routing = (pm.load_json(pending_route_path, None) or pm.load_json(route_path, None)) if base_proposal is not None else None
    if repair_rid and not isinstance(routing, dict):
        repair_rid = ""
        routing_issue = repair_code.startswith("routing_")
    if routing is not None:
        if pending_route_path.is_file():
            for row in routing.get("routes", []):
                rid, flow_id = str(row.get("requirement_id") or ""), row.get("flow_id")
                if row.get("disposition") == "flow" and rid in permitted and flow_id and permitted[rid] is not None:
                    permitted[rid].add(str(flow_id))
        cached_errors = pm.validate_candidate_routing_envelope(routing, identity, permitted)
        cached_errors.extend(pm.validate_candidate_routing(routing.get("routes", []), permitted, requirement_context, prepared))
        if cached_errors:
            raise pm.MVGSegmentRoutingError(";".join(sorted(set(cached_errors))), [{"code": c, "path": "routing"} for c in sorted(set(cached_errors))])
    incumbent_routing = deepcopy(routing) if isinstance(routing, dict) else None
    if not isinstance(routing, dict) or routing_issue:
        routing_prompt = _build_routing_prompt(prepared, requirement_context, permitted, capabilities, task_views)
        route_permitted, current_flow = permitted, None
        if repair_rid:
            route_permitted, current_flow, extra = _prepare_routing_repair_scope(
                prepared, routing, permitted, repair_rid=repair_rid, planning_scope=planning_scope,
                task_views=task_views, task_ids=task_ids, capability_members=capability_members,
            )
            routing_prompt += extra
        routing = _invoke_routing_retries(
            invoke, run_dir, workspace, prepared, attempt=attempt, identity=identity,
            routing_prompt=routing_prompt, route_permitted=route_permitted, requirement_context=requirement_context,
            incumbent_routing=incumbent_routing, repair_issue=repair_issue,
            repair_rid=repair_rid, current_flow=current_flow, receipts=receipts,
        )
        pm.atomic_json(pending_route_path, routing)
    envelope_errors = pm.validate_candidate_routing_envelope(routing, identity, permitted)
    envelope_errors.extend(pm.validate_candidate_routing(routing.get("routes", []), permitted, requirement_context, prepared))
    if envelope_errors:
        raise pm.MVGSegmentRoutingError(";".join(sorted(set(envelope_errors))), [{"code": c, "path": "routing"} for c in sorted(set(envelope_errors))])
    routing_by_req = {row["requirement_id"]: row for row in routing["routes"]}
    source_gaps = [row["requirement_id"] for row in routing["routes"] if row["disposition"] == "source_gap"]
    if source_gaps:
        raise pm.MVGRoutingSourceGapError([rid + ":" + routing_by_req[rid]["rationale"] for rid in source_gaps])
    return routing, incumbent_routing, repair_rid


def _apply_routing_to_flow_scopes(
    routing: dict[str, Any],
    flow_scopes: list[dict[str, Any]],
    *,
    planning_scope: dict[str, Any] | None,
    repair_rid: str,
    requirement_context: dict[str, dict[str, Any]],
    capability_members: dict[str, list[str]],
    capabilities: dict[str, Any],
    task_views: list[dict[str, Any]],
    task_ids: list[int],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    routing_by_requirement = {row["requirement_id"]: row for row in routing["routes"]}
    if planning_scope is None:
        routed_flows: dict[str, list[str]] = {}
        for row in routing["routes"]:
            if row["disposition"] == "flow":
                routed_flows.setdefault(row["flow_id"], []).append(row["requirement_id"])
        built: list[dict[str, Any]] = []
        for flow_id, requirement_ids in routed_flows.items():
            selected_caps = {cid for rid in requirement_ids for cid in capability_members.get(rid, [])}
            evidence_tasks = {
                int(view["taskmaster_id"])
                for view in task_views
                if str(view.get("taskmaster_id", "")).isdigit()
                and int(view["taskmaster_id"]) in task_ids
                and set(requirement_ids).intersection(pm._list_field(view, "semantic_refs"))
            }
            built.append({
                "scope_id": flow_id,
                "requirement_ids": requirement_ids,
                "requirements": [requirement_context[rid] for rid in requirement_ids],
                "task_ids": sorted(evidence_tasks),
                "capabilities": [cap for cap in capabilities.get("capabilities", []) if cap.get("capability_id") in selected_caps],
            })
        return built, routing_by_requirement
    for scope in flow_scopes:
        scope["requirement_ids"] = [
            rid for rid in scope["requirement_ids"]
            if routing_by_requirement[rid].get("flow_id") == scope["scope_id"]
        ]
        scope["requirements"] = [row for row in scope["requirements"] if row["requirement_id"] in scope["requirement_ids"]]
    if repair_rid:
        scope_by_id = {str(scope["scope_id"]): scope for scope in flow_scopes}
        for rid, route in routing_by_requirement.items():
            if route.get("disposition") != "flow":
                continue
            scope = scope_by_id.get(str(route.get("flow_id") or ""))
            if scope is None:
                continue
            if rid not in scope["requirement_ids"]:
                scope["requirement_ids"].append(rid)
            if not any(row.get("requirement_id") == rid for row in scope["requirements"]):
                scope["requirements"].append(requirement_context[rid])
            scope["capabilities"] = [
                cap for cap in capabilities.get("capabilities", [])
                if cap.get("capability_id") in {cid for r in scope["requirement_ids"] for cid in capability_members.get(r, [])}
            ]
    return [scope for scope in flow_scopes if scope["requirement_ids"]], routing_by_requirement


EXPORTS = ()
