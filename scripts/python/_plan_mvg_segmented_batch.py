"""Segmented MVG request building, batched execution, and final proposal assembly."""

from __future__ import annotations

import concurrent.futures
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm
from _plan_mvg_segmented_assemble import _assemble_segmented_proposal
from _plan_mvg_segmented_exec import _execute_segment_request
from _plan_mvg_segmented_routing import (
    _apply_routing_to_flow_scopes,
    _remap_frozen_flow_scopes,
    _resolve_candidate_routing,
)


def _collect_segmented_paths(
    prepared: Path,
    workspace: Path,
    task_ids: list[int],
    planning_scope: dict[str, Any] | None,
) -> dict[str, Any]:
    model_context = pm.load_json(workspace / "model-context.json", {})
    all_task_views = model_context.get("task_views", [])
    all_test_views = pm.load_json(workspace / "test-context.json", {}).get("task_views", [])
    source_manifest = pm.load_json(prepared / "source-manifest.v1.json", {})
    manifest_sources = {
        str(row.get("path")).replace("\\", "/")
        for row in source_manifest.get("sources", [])
        if isinstance(row, dict) and str(row.get("path") or "").strip()
    }
    source_paths = sorted(
        manifest_sources
        | {
            str(v).split(":", 1)[0]
            for row in all_task_views
            if int(row.get("taskmaster_id", -1)) in set(task_ids)
            for v in pm._list_field(row, "source_refs") if str(v).strip()
        }
    )
    if planning_scope is not None and planning_scope.get("source_paths"):
        source_paths = sorted(
            (set(source_paths) | {str(v).replace("\\", "/") for v in planning_scope["source_paths"] if str(v).strip()})
            & set(planning_scope["source_paths"])
        )
    contracts_dir = prepared / "references" / "Game.Core" / "Contracts"
    contract_paths = sorted(
        path.relative_to(prepared / "references").as_posix()
        for path in contracts_dir.rglob("*.cs") if path.is_file()
    ) if contracts_dir.is_dir() else []
    if planning_scope is not None and planning_scope.get("contract_refs"):
        contract_paths = sorted(set(contract_paths) & {str(v).replace("\\", "/") for v in planning_scope["contract_refs"]})
    prepared_reference_paths = sorted({
        path.relative_to(prepared / family).as_posix()
        for family in ("sources", "references")
        for path in (prepared / family).rglob("*") if path.is_file()
    })
    frozen_manifest = pm.load_json(prepared / "existing-manifest.json", {})
    available_test_paths = sorted(
        {str(v).replace("\\", "/") for row in all_test_views for v in pm._list_field(row, "test_refs") if str(v).strip()}
        | {
            str(row["path"]).replace("\\", "/")
            for row in frozen_manifest.get("tests", [])
            if isinstance(row, dict) and row.get("path")
            and pm._prepared_reference(prepared, str(row["path"]).replace("\\", "/")) is not None
        }
    )
    return {
        "model_context": model_context,
        "all_task_views": all_task_views,
        "all_test_views": all_test_views,
        "source_paths": source_paths,
        "contract_paths": contract_paths,
        "prepared_reference_paths": prepared_reference_paths,
        "frozen_manifest": frozen_manifest,
        "available_test_paths": available_test_paths,
    }


def _build_segmented_requests(
    run_dir: Path,
    flow_scopes: list[dict[str, Any]],
    semantics: dict[str, Any],
    task_views: list[dict[str, Any]],
    task_ids: list[int],
    capability_members: dict[str, list[str]],
    routing_by_requirement: dict[str, dict[str, Any]],
    frozen_manifest: dict[str, Any],
    planning_scope: dict[str, Any] | None,
    allowed_requirement_ids: set[str] | None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    frozen_tests_by_flow = {
        str(row.get("id")): sorted({str(v) for v in row.get("test_ids", []) if str(v).strip()})
        for row in frozen_manifest.get("flows", []) if isinstance(row, dict)
    }
    frozen_flows_by_id = {
        str(row.get("id")): row for row in frozen_manifest.get("flows", []) if isinstance(row, dict)
    }
    requests: list[dict[str, Any]] = []
    for scope in flow_scopes:
        requests.append({
            "section": "flows", "scope_id": scope["scope_id"],
            "requirements": scope["requirements"], "requirement_ids": scope["requirement_ids"],
            "task_ids": scope["task_ids"], "capabilities": scope["capabilities"],
            "allow_exact_flow_id": True,
            "test_ids": sorted(frozen_tests_by_flow.get(scope["scope_id"], [])) if planning_scope else [],
            **({"incumbent_flow": frozen_flows_by_id[scope["scope_id"]]}
               if planning_scope is not None and scope["scope_id"] in frozen_flows_by_id else {}),
        })
    req_context = {str(row["requirement_id"]): row for row in pm._active_delivery_requirements(semantics)}
    for scope in pm.build_segment_scope(semantics, task_ids, batch_size=1, allowed_requirement_ids=allowed_requirement_ids):
        selected_reqs = set(scope["requirements"])
        scoped_tasks = sorted({
            int(row.get("taskmaster_id"))
            for row in task_views
            if isinstance(row, dict) and str(row.get("taskmaster_id") or "").isdigit()
            and int(row.get("taskmaster_id")) in set(task_ids)
            and selected_reqs.intersection({
                str(v) for v in (
                    row.get("semantic_refs") if isinstance(row.get("semantic_refs"), list)
                    else pm._list_field(row, "requirement_ids")
                )
            })
        })
        coverage_rows = []
        for rid in scope["requirements"]:
            row = req_context.get(rid)
            if not row:
                continue
            bounded = {k: row.get(k) for k in ("requirement_id", "kind", "statement", "priority", "owner_hint", "non_task_sinks")}
            bounded["capability_refs"] = capability_members.get(rid, [])
            coverage_rows.append(bounded)
        requests.append({
            "section": "coverage", "scope_id": f"coverage-{len(requests) + 1:02d}",
            "requirements": coverage_rows, "requirement_ids": scope["requirements"],
            "task_ids": scoped_tasks,
            "coverage_routes": [routing_by_requirement[rid] for rid in scope["requirements"]],
        })
    for start in range(0, len(flow_scopes), 3):
        scoped_scopes = flow_scopes[start:start + 3]
        requests.append({
            "section": "entrypoints", "scope_id": f"entrypoints-{start // 3 + 1:02d}",
            "requirements": [], "requirement_ids": [],
            "task_ids": sorted({tid for s in scoped_scopes for tid in s["task_ids"]}),
            "flow_scope_ids": [s["scope_id"] for s in scoped_scopes],
            "capabilities": [cap for s in scoped_scopes for cap in s["capabilities"]],
        })
    requests.extend(pm.build_test_segment_requests(
        flow_scopes, planning_scope,
        pm.load_json(run_dir / "analysis-input/existing-manifest.json", {}) if planning_scope is not None else None,
    ))
    for request in requests:
        if request["section"] == "tests":
            request["allow_exact_flow_id"] = True
    return requests, req_context


def _make_needs_repair(
    requests: list[dict[str, Any]],
    repair_issue: dict[str, Any] | None,
    base_proposal: dict[str, Any] | None,
    routing: dict[str, Any],
    incumbent_routing: dict[str, Any] | None,
    repair_rid: str,
) -> Any:
    repair_code = str((repair_issue or {}).get("code", ""))
    coverage_only = bool(repair_issue and repair_code.startswith("coverage_"))
    repair_requirement = repair_code.split(":", 2)[1] if coverage_only and repair_code.count(":") >= 1 else ""
    repair_indexes = pm.route_candidate_repair_requests(requests, repair_issue or {}, base_proposal)
    repair_flow_ids: set[str] = set()
    if repair_rid and isinstance(routing, dict):
        old_route = next((r for r in (incumbent_routing or {}).get("routes", []) if r.get("requirement_id") == repair_rid), None)
        new_route = next((r for r in routing.get("routes", []) if r.get("requirement_id") == repair_rid), None)
        repair_flow_ids = {
            str(r.get("flow_id")) for r in (old_route, new_route)
            if isinstance(r, dict) and r.get("disposition") == "flow" and r.get("flow_id")
        }
        for idx, req in enumerate(requests, start=1):
            if (
                (req.get("section") == "flows" and req.get("scope_id") in repair_flow_ids)
                or (req.get("section") in {"tests", "entrypoints"} and repair_flow_ids.intersection(req.get("flow_scope_ids", [])))
            ):
                repair_indexes.add(idx)

    def needs_repair(index: int, request: dict[str, Any]) -> bool:
        if not repair_issue or index not in repair_indexes:
            return False
        if repair_code.startswith("segment_flow_change_review_missing:"):
            return request["section"] == "flows" and request.get("scope_id") == repair_code.split(":", 1)[1].strip()
        if repair_rid:
            if request["section"] == "coverage":
                return repair_rid in request.get("requirement_ids", [])
            if request["section"] == "flows":
                return request.get("scope_id") in repair_flow_ids
            if request["section"] in {"tests", "entrypoints"}:
                return bool(repair_flow_ids.intersection(request.get("flow_scope_ids", [])))
            return False
        if not coverage_only:
            return True
        return request["section"] == "coverage" and (not repair_requirement or repair_requirement in request.get("requirement_ids", []))

    return needs_repair


def _execute_segment_batch(
    batch: list[tuple[int, dict[str, Any]]],
    flow_context: list[dict[str, Any]],
    ctx: dict[str, Any],
) -> list[tuple[int, dict[str, Any], dict[str, Any]]]:
    if not batch:
        return []
    reusable: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
    pending: list[tuple[int, dict[str, Any]]] = []
    base_proposal = ctx["base_proposal"]
    for index, request in batch:
        cached = None if ctx["needs_repair"](index, request) else pm.load_reusable_segment(
            ctx["run_dir"], current_attempt=ctx["attempt"], index=index, section=request["section"],
            identity=ctx["identity"], scope_id=request["scope_id"], prepared=ctx["prepared"],
            available_source_paths=ctx["source_paths"], available_contract_paths=ctx["contract_paths"],
            available_test_paths=ctx["available_test_paths"], routing_request=request, flow_context=flow_context,
        )
        if base_proposal is not None and not ctx["needs_repair"](index, request):
            key = {"flows": "flows", "coverage": "coverage_table", "entrypoints": "entrypoints", "tests": "tests"}[request["section"]]
            prior_rows = base_proposal.get("manifest_candidate", {}).get(key, []) if key == "flows" else base_proposal.get(key, [])
            if key == "flows":
                prior_rows = [r for r in prior_rows if r.get("id") == request["scope_id"] or str(r.get("id", "")).startswith(request["scope_id"] + "-")]
            elif key == "coverage_table":
                prior_rows = [r for r in prior_rows if r.get("requirement_id") in request["requirement_ids"]]
            elif key == "entrypoints":
                prior_rows = [r for r in prior_rows if r.get("owner_task") in request["task_ids"]]
            elif key == "tests":
                prior_rows = [r for r in prior_rows if r.get("flow_id") in request.get("flow_scope_ids", []) or r.get("id") in request.get("test_ids", [])]
            cached = {"section": request["section"], key: deepcopy(prior_rows)}
            if key == "flows":
                cached["change_reviews"] = [
                    deepcopy(r) for r in base_proposal.get("change_reviews", [])
                    if r.get("id") in {flow.get("id") for flow in prior_rows}
                ]
        if cached is None:
            pending.append((index, request))
        else:
            reusable.append((index, cached, {"section": request["section"], "index": index, "reused_from_prior_attempt": True}))
    if pending:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, len(pending))) as executor:
            futures = [executor.submit(_execute_segment_request, idx, req, flow_context, ctx) for idx, req in pending]
            generated = [future.result() for future in futures]
    else:
        generated = []
    return sorted(reusable + generated, key=lambda row: row[0])


def _run_segmented_batches(
    indexed: list[tuple[int, dict[str, Any]]],
    exec_ctx: dict[str, Any],
    planning_scope: dict[str, Any] | None,
    frozen_manifest: dict[str, Any],
    segments: list[dict[str, Any]],
    receipts: list[dict[str, Any]],
) -> dict[str, Any] | None:
    flow_results = _execute_segment_batch([(i, r) for i, r in indexed if r["section"] == "flows"], [], exec_ctx)
    segments.extend(parsed for _, parsed, _ in flow_results)
    receipts.extend(receipt for _, _, receipt in flow_results)
    flow_context = [row for _, parsed, _ in flow_results for row in (parsed.get("flows", []) or []) if isinstance(row, dict)]
    final_projection = None
    if planning_scope is not None:
        final_projection = pm.preserve_frozen_manifest_baseline(
            pm.merge_planning_segments({"manifest_candidate": frozen_manifest}, segments),
            frozen_manifest, planning_scope,
        )
        flow_context = final_projection["manifest_candidate"]["flows"]
        for seg in segments:
            if seg.get("section") == "flows":
                ids = {row.get("id") for row in seg.get("flows", [])}
                seg["flows"] = [deepcopy(row) for row in flow_context if row.get("id") in ids]
    other_results = _execute_segment_batch([(i, r) for i, r in indexed if r["section"] != "flows"], flow_context, exec_ctx)
    segments.extend(parsed for _, parsed, _ in other_results)
    receipts.extend(receipt for _, _, receipt in other_results)
    return final_projection


def invoke_segmented(
    invoke: Any,
    run_dir: Path,
    state: dict[str, Any],
    attempt: int,
    full_prompt: str,
    workspace: Path,
    *,
    semantics: dict[str, Any],
    task_ids: list[int],
    base_proposal: dict[str, Any] | None = None,
    planning_scope: dict[str, Any] | None = None,
    repair_issue: dict[str, Any] | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Run bounded section requests and assemble a proposal-shaped document."""
    identity = str(state.get("analysis_identity_sha256") or "")
    (workspace / "segments").mkdir(parents=True, exist_ok=True)
    pm.write_model_context(run_dir, workspace, semantics, task_ids)
    segments: list[dict[str, Any]] = []
    receipts: list[dict[str, Any]] = []
    task_views = [
        row for name in ("tasks_back.json", "tasks_gameplay.json")
        for row in (pm.load_json(run_dir / "analysis-input/task-views" / name, []) or [])
        if isinstance(row, dict)
    ]
    capabilities = pm.load_json(run_dir / "analysis-input/capabilities.v1.json", {})
    _, _, capability_members = pm._capability_membership(capabilities)
    allowed_req_ids = set(planning_scope.get("requirement_ids", [])) if planning_scope is not None else None
    flow_scopes = pm.build_flow_scopes(semantics, capabilities, task_views, task_ids, allowed_requirement_ids=allowed_req_ids)
    if planning_scope is not None and planning_scope.get("flow_ids"):
        flow_scopes = _remap_frozen_flow_scopes(run_dir, flow_scopes, planning_scope, task_views, capabilities, task_ids)
    prepared = run_dir / "analysis-input"
    req_context = {
        str(row["requirement_id"]): row
        for row in pm._active_delivery_requirements(semantics)
        if allowed_req_ids is None or str(row["requirement_id"]) in allowed_req_ids
    }
    routing, incumbent_routing, repair_rid = _resolve_candidate_routing(
        invoke, run_dir, workspace, prepared, attempt=attempt, identity=identity,
        flow_scopes=flow_scopes, requirement_context=req_context, capability_members=capability_members,
        capabilities=capabilities, task_views=task_views, task_ids=task_ids,
        base_proposal=base_proposal, planning_scope=planning_scope, repair_issue=repair_issue, receipts=receipts,
    )
    flow_scopes, routing_by_req = _apply_routing_to_flow_scopes(
        routing, flow_scopes, planning_scope=planning_scope, repair_rid=repair_rid,
        requirement_context=req_context, capability_members=capability_members,
        capabilities=capabilities, task_views=task_views, task_ids=task_ids,
    )
    paths_ctx = _collect_segmented_paths(prepared, workspace, task_ids, planning_scope)
    requests, full_req_context = _build_segmented_requests(
        run_dir, flow_scopes, semantics, task_views, task_ids, capability_members,
        routing_by_req, paths_ctx["frozen_manifest"], planning_scope, allowed_req_ids,
    )
    exec_ctx = {
        **paths_ctx, "invoke": invoke, "run_dir": run_dir, "workspace": workspace, "prepared": prepared,
        "identity": identity, "attempt": attempt, "base_proposal": base_proposal,
        "planning_scope": planning_scope, "repair_issue": repair_issue, "repair_rid": repair_rid,
        "routing_by_requirement": routing_by_req, "requirement_context": full_req_context,
        "needs_repair": _make_needs_repair(requests, repair_issue, base_proposal, routing, incumbent_routing, repair_rid),
    }
    final_projection = _run_segmented_batches(
        list(enumerate(requests, start=1)), exec_ctx, planning_scope, paths_ctx["frozen_manifest"], segments, receipts,
    )
    output = _assemble_segmented_proposal(
        run_dir, workspace, state, identity=identity, attempt=attempt, segments=segments,
        base_proposal=base_proposal, planning_scope=planning_scope,
        frozen_manifest=paths_ctx["frozen_manifest"], final_projection=final_projection,
    )
    return output, {"attempt": attempt, "segmented": True, "segments": receipts}


EXPORTS = ("invoke_segmented",)
