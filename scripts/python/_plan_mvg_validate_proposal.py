"""Deterministic MVG proposal validation against prepared snapshots and scopes."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _load_prepared_validation_snapshots(
    root: Path,
    state: dict[str, Any],
    prepared: Path,
    errors: list[str],
) -> tuple[dict[str, Any], dict[str, Any], set[str], set[str], set[int], list[dict[str, Any]]]:
    has_cap_sha = bool(state.get("capabilities_sha256"))
    capabilities = pm.load_json(prepared / "capabilities.v1.json", None)
    if not isinstance(capabilities, dict) or capabilities.get("schema_version") != "newrouge.capabilities.v1":
        if has_cap_sha:
            errors.append("prepared_capability_snapshot_missing")
            capabilities = {}
        else:
            capabilities = pm.load_json(root / str(state["capabilities_path"]), {})
    known_caps = {str(row.get("capability_id")) for row in capabilities.get("capabilities", []) if isinstance(row, dict)}
    semantics = pm.load_json(prepared / "semantic-requirements.v1.json", None)
    if not isinstance(semantics, dict) or not isinstance(semantics.get("requirements"), list):
        if has_cap_sha:
            errors.append("prepared_semantic_requirements_snapshot_missing")
            semantics = {"requirements": []}
        else:
            semantics = pm.load_json(root / pm.SEMANTICS, {})
    known_requirements = {str(row.get("requirement_id")) for row in semantics.get("requirements", []) if isinstance(row, dict)}
    task_master_path = prepared / "task-master.json"
    task_master = pm.load_json(task_master_path, None) if task_master_path.is_file() else None
    if not isinstance(task_master, dict):
        if has_cap_sha:
            errors.append("prepared_task_master_snapshot_missing")
            task_master = {"master": {"tasks": []}}
        else:
            live_tm = root / ".taskmaster/tasks/tasks.json"
            task_master = pm.load_json(live_tm, {"tasks": []}) if live_tm.is_file() else {"tasks": []}
    from _capability_input_integrity import task_master_identity, task_master_rows

    known_tasks = {
        int(task_master_identity(row))
        for row in task_master_rows(task_master)
        if isinstance(row, dict) and task_master_identity(row) is not None and task_master_identity(row).isdigit()
    }
    prepared_task_views: list[dict[str, Any]] = []
    for name in ("tasks_back.json", "tasks_gameplay.json"):
        payload = pm.load_json(prepared / "task-views" / name, None)
        if not isinstance(payload, list):
            if has_cap_sha:
                errors.append(f"prepared_task_view_snapshot_missing:{name}")
                payload = []
            else:
                payload = pm.load_json(root / ".taskmaster/tasks" / name, [])
        if isinstance(payload, list):
            prepared_task_views.extend(row for row in payload if isinstance(row, dict))
    return capabilities, semantics, known_caps, known_requirements, known_tasks, prepared_task_views


def _validate_manifest_planning_scope(
    proposal: dict[str, Any],
    manifest: dict[str, Any],
    allowed: dict[str, Any],
    errors: list[str],
) -> None:
    def scope_error(kind: str, value: Any) -> None:
        errors.append(f"manifest_scope_violation:{kind}:{value}")

    allowed_flows = set(allowed.get("flow_ids", []))
    allowed_requirements = set(allowed.get("requirement_ids", []))
    allowed_capabilities = set(allowed.get("capability_refs", []))
    allowed_tasks = set(allowed.get("task_ids", []))
    allowed_tests = set(allowed.get("test_ids", []))
    allowed_sources = set(allowed.get("source_paths", []))
    allowed_contracts = set(allowed.get("contract_refs", []))
    allowed_test_paths = set(allowed.get("test_paths", []))
    extension_ids: set[str] = set()
    if allowed.get("allow_planned_verification"):
        flows_by_id = {str(flow.get("id")): flow for flow in manifest.get("flows", [])}
        for test in manifest.get("tests", []):
            if not isinstance(test, dict) or str(test.get("id")) in allowed_tests:
                continue
            ext_errors = pm.planned_verification_errors(test, flows_by_id.get(str(test.get("flow_id")), {}))
            if not ext_errors:
                extension_ids.add(str(test.get("id")))
            else:
                errors.extend(ext_errors)
    actual_flows = {str(row.get("id")) for row in manifest.get("flows", []) if isinstance(row, dict)}
    for flow_id in sorted(actual_flows - allowed_flows):
        scope_error("flow", flow_id)
    for required in sorted(allowed_flows - actual_flows):
        scope_error("missing_flow", required)
    for flow in manifest.get("flows", []):
        if not isinstance(flow, dict):
            continue
        for value in flow.get("requirement_ids", []):
            if str(value) not in allowed_requirements:
                scope_error("requirement", value)
        for value in flow.get("capability_refs", []):
            if str(value) not in allowed_capabilities:
                scope_error("capability", value)
        for value in flow.get("task_ids", []):
            if type(value) is not int or value not in allowed_tasks:
                scope_error("task", value)
        for value in flow.get("test_ids", []):
            if str(value) not in allowed_tests | extension_ids:
                scope_error("test", value)
        for value in flow.get("source_paths", []):
            if str(value).replace("\\", "/") not in allowed_sources:
                scope_error("source", value)
        for handoff in flow.get("handoffs", []):
            if isinstance(handoff, dict):
                contract = str(handoff.get("contract_ref") or "").split("#", 1)[0].replace("\\", "/")
                if contract not in allowed_contracts:
                    scope_error("contract", contract)
                for extra in handoff.get("contract_refs", []) or []:
                    extra_ref = str(extra).split("#", 1)[0].replace("\\", "/")
                    if extra_ref not in allowed_contracts:
                        scope_error("contract", extra_ref)
    for test in manifest.get("tests", []):
        if isinstance(test, dict):
            if str(test.get("id")) not in allowed_tests | extension_ids:
                scope_error("test", test.get("id"))
            test_path = str(test.get("path") or "").split("#", 1)[0].replace("\\", "/")
            if test_path not in allowed_test_paths and str(test.get("id")) not in extension_ids:
                scope_error("test_path", test_path)
    for row in proposal.get("coverage_table", []):
        if isinstance(row, dict) and str(row.get("requirement_id")) not in allowed_requirements:
            scope_error("coverage_requirement", row.get("requirement_id"))
    for row in proposal.get("entrypoints", []):
        if isinstance(row, dict) and row.get("owner_task") not in allowed_tasks:
            scope_error("entrypoint_task", row.get("owner_task"))


def _validate_proposal_entrypoints(
    root: Path,
    prepared: Path,
    proposal: dict[str, Any],
    known_tasks: set[int],
    errors: list[str],
) -> None:
    for row in proposal.get("entrypoints", []):
        if not isinstance(row, dict):
            errors.append("invalid_entrypoint")
            continue
        status = str(row.get("status") or "")
        owner = row.get("owner_task")
        path = str(row.get("path") or "").strip()
        if path.replace("\\", "/").lower().startswith(("game.core/contracts/", "game.core.tests/", "tests.godot/")):
            errors.append(f"entrypoint_non_executable_evidence:{path}")
        if type(owner) is not int or owner not in known_tasks:
            errors.append(f"entrypoint_unknown_owner:{owner}")
        if status == "existing_verified":
            if not path:
                errors.append("verified_entrypoint_missing_path")
                continue
            try:
                resolved = pm.repo_path(root, path)
            except ValueError:
                errors.append(f"verified_entrypoint_invalid_path:{path}")
                continue
            if not resolved.is_file():
                errors.append(f"verified_entrypoint_missing:{path}")
            else:
                if not any((prepared / prefix / path).is_file() for prefix in ("references", "sources")):
                    errors.append(f"verified_entrypoint_not_prepared:{path}")
                symbol = str(row.get("symbol") or "").strip()
                if not symbol or symbol.split(".")[-1] not in resolved.read_text(encoding="utf-8"):
                    errors.append(f"verified_entrypoint_symbol_missing:{path}")
        elif status == "planned":
            if not path:
                errors.append(f"planned_entrypoint_missing_path:{owner}")
            else:
                pm.repo_path(root, path)
            for field in ("symbol", "inputs", "state", "assertions", "implementation_acceptance"):
                if row.get(field) in (None, "", [], {}):
                    errors.append(f"planned_entrypoint_missing_{field}:{path or owner}")
        else:
            errors.append(f"invalid_entrypoint_status:{status}")


def _check_accounting_and_coverage(
    root: Path,
    state: dict[str, Any],
    original_proposal: dict[str, Any],
    proposal: dict[str, Any],
    manifest: dict[str, Any],
    prepared: Path,
    append_requirement_ids: set[str] | None,
    check_originals: bool,
    errors: list[str],
) -> tuple[set[str], set[str], set[int]]:
    accounting_index = pm.load_json(prepared / "analysis-index.json", {})
    legacy_accounting = (
        state.get("generation_strategy") in {
            "independent-candidates-single", "independent-candidates-segmented",
            "independent-candidates-capability-append",
        }
        and not state.get("capabilities_sha256")
    )
    skip_legacy = legacy_accounting and not any(
        key in original_proposal for key in ("requirement_verification", "requirement_evidence")
    )
    if not skip_legacy:
        errors.extend(pm.protocol_errors(accounting_index, original_proposal))
        from _mvg_requirement_accounting import protocol_errors as req_accounting_protocol_errors
        errors.extend(req_accounting_protocol_errors(accounting_index, original_proposal))
    capabilities, semantics, known_caps, known_requirements, known_tasks, prepared_task_views = (
        _load_prepared_validation_snapshots(root, state, prepared, errors)
    )
    from _mvg_planning_review import coverage_errors, prepared_evidence_errors

    planning_scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    scoped_req_ids = set(planning_scope.get("requirement_ids", [])) if planning_scope is not None else None
    coverage_proposal = proposal
    if append_requirement_ids is not None:
        scoped_req_ids = append_requirement_ids
        coverage_proposal = deepcopy(proposal)

        def append_flow_reqs(flow: dict[str, Any]) -> set[str]:
            if "requirement_ids" in flow:
                return set(flow["requirement_ids"])
            return {
                rid for row in prepared_task_views if row.get("taskmaster_id") in flow.get("task_ids", [])
                for rid in row.get("semantic_refs", row.get("requirement_ids", []))
            }

        coverage_proposal["manifest_candidate"]["flows"] = [
            flow for flow in manifest.get("flows", [])
            if append_flow_reqs(flow).intersection(append_requirement_ids)
        ]
    errors.extend(coverage_errors(root, coverage_proposal, semantics, capabilities, prepared_task_views, scoped_req_ids))
    errors.extend(prepared_evidence_errors(root, proposal, prepared, check_originals=check_originals))
    return known_caps, known_requirements, known_tasks


def _check_flow_references(
    manifest: dict[str, Any],
    known_caps: set[str],
    known_requirements: set[str],
    known_tasks: set[int],
    errors: list[str],
) -> None:
    for flow in manifest.get("flows", []):
        if not isinstance(flow, dict):
            continue
        for cid in flow.get("capability_refs", []):
            if str(cid) not in known_caps:
                errors.append(f"unknown_capability_ref:{cid}")
        for rid in flow.get("requirement_ids", []):
            if str(rid) not in known_requirements:
                errors.append(f"unknown_requirement_ref:{rid}")
        for tid in flow.get("task_ids", []):
            if type(tid) is not int or tid not in known_tasks:
                errors.append(f"unknown_task_id:{tid}")


def validate_proposal(
    root: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    *,
    append_requirement_ids: set[str] | None = None,
    check_originals: bool = True,
) -> dict[str, Any]:
    from _b_route_planning_runtime import enabled, machine

    if enabled(state):
        errors = machine(root, state, proposal)
        return {"status": "blocked" if errors else "passed", "errors": errors}
    errors = []
    original_proposal = proposal
    if isinstance(proposal, dict) and not any(
        key in proposal for key in ("requirement_verification", "requirement_evidence")
    ):
        from _mvg_requirement_accounting import project_accounting
        proposal = project_accounting(proposal)
    if proposal.get("schema_version") != pm.PROPOSAL_SCHEMA:
        errors.append("invalid_proposal_schema")
    if proposal.get("analysis_identity_sha256") != state.get("analysis_identity_sha256"):
        errors.append("analysis_identity_mismatch")
    planning_status = str(proposal.get("planning_status") or "").strip()
    if planning_status not in {"draft", "ready_for_validation"}:
        errors.append("invalid_planning_status")
    gaps = proposal.get("gaps")
    if not isinstance(gaps, list):
        errors.append("gaps_not_array")
        gaps = []
    manifest = proposal.get("manifest_candidate")
    if not isinstance(manifest, dict):
        return {"status": "blocked", "errors": errors + ["manifest_candidate_missing"]}
    from _mvg_requirement_accounting import key_errors, manifest_key_errors, verification_rows

    shape_errors = manifest_key_errors(proposal) + key_errors(proposal)
    if shape_errors:
        return {"status": "blocked", "errors": errors + shape_errors, "formal_applicable": False, "formal_blockers": []}
    manifest_errors = pm.validate_manifest(root, manifest, executable=False)
    if append_requirement_ids is not None and not manifest.get("flows"):
        manifest_errors = [err for err in manifest_errors if err != "At least one flow and test are required"]
    errors.extend(manifest_errors)
    prepared = pm._run_dir(root, str(state.get("run_id"))) / "analysis-input"
    known_caps, known_requirements, known_tasks = _check_accounting_and_coverage(
        root, state, original_proposal, proposal, manifest, prepared,
        append_requirement_ids, check_originals, errors,
    )
    _check_flow_references(manifest, known_caps, known_requirements, known_tasks, errors)
    planning_scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    if planning_scope is not None:
        _validate_manifest_planning_scope(proposal, manifest, planning_scope, errors)
    _validate_proposal_entrypoints(root, prepared, proposal, known_tasks, errors)
    status = "passed" if not errors else "blocked"
    formal_blockers: list[str] = []
    verification = verification_rows(proposal)
    if isinstance(verification, list):
        formal_blockers.extend(
            "requirement_source_gap:" + row["requirement_id"]
            for row in verification
            if isinstance(row, dict) and isinstance(row.get("requirement_id"), str) and row.get("disposition") == "source_gap"
        )
    if planning_status != "ready_for_validation":
        formal_blockers.append("planning_status_not_ready")
    if gaps:
        formal_blockers.append("unresolved_gaps")
    return {
        "status": status, "errors": sorted(set(errors)), "planning_status": planning_status,
        "unresolved_gap_count": len(gaps), "formal_applicable": status == "passed" and not formal_blockers,
        "formal_blockers": formal_blockers,
    }


EXPORTS = ("validate_proposal",)
