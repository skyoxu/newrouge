"""Transactional MVG apply and handoff rebind implementation helpers."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _resume_existing_apply_journal(
    root: Path,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    run_id: str,
    journal_path: Path,
) -> dict[str, Any]:
    from _mvg_planning_boundary import validate_journal_targets
    from _mvg_planning_completion import FIELD, unavailable
    from _planning_apply_journal import resume_journal

    journal = pm.load_json(journal_path, {})
    validate_journal_targets(root, run_id, state.get("manifest_path"), journal)
    try:
        pm._validate_apply_checkpoint_binding(root, run_dir, state, journal)
        pm._validate_apply_accounting(root, run_dir, state, journal)
    except (TypeError, KeyError, AttributeError, UnicodeError) as exc:
        raise ValueError("MVG journal accounting malformed:" + type(exc).__name__) from exc
    result = dict(resume_journal(root, journal_path, pm.atomic_json))
    result.pop("_mvg_checkpoint_binding", None)
    if FIELD not in result and "planning_complete" in result:
        result[FIELD] = unavailable()
        result["planning_complete"] = None
    state.update(
        phase="applied",
        applied=True,
        applied_manifest_sha256=result["manifest_sha256"],
        post_apply_task_readiness=result["post_apply_task_readiness"],
        involved_task_ids=result["handoff_review_required_tasks"],
        handoff_review_required_tasks=result["handoff_review_required_tasks"],
    )
    trace = pm.load_json(root / result["trace_path"], {})
    state["handoff_bindings"] = dict(trace.get("handoff_bindings") or {})
    pm.atomic_json(run_path, state)
    pm.atomic_json(run_dir / "apply-summary.json", result)
    return result


def _build_apply_trace_and_result(
    root: Path,
    run_dir: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    validation: dict[str, Any],
    manifest_path: Path,
    trace_path: Path,
    updated: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    from _mvg_planning_completion import FIELD, bound_report
    from _mvg_requirement_accounting import PROTOCOL, PROTOCOL_FIELD, freeze_accounting_sources
    from chapter5_semantic_reconciliation import load_task_readiness

    trace = pm.project_routes(proposal)
    if state.get(PROTOCOL_FIELD) == PROTOCOL:
        trace[PROTOCOL_FIELD] = PROTOCOL
        trace.update(freeze_accounting_sources(proposal, run_dir / "analysis-input"))
    trace["applied_manifest_candidate"] = deepcopy(updated)
    trace["applied_manifest_path"] = manifest_path.resolve().relative_to(root.resolve()).as_posix()
    trace["applied_manifest_sha256"] = pm.text_sha(json.dumps(updated, ensure_ascii=False, indent=2) + "\n")
    trace["capabilities_sha256"] = state["capabilities_sha256"]
    trace["applied_at_utc"] = pm.now()
    trace[FIELD] = deepcopy(validation[FIELD])
    if bound_report(trace, updated, state["manifest_path"]).get("planning_complete") is not True:
        raise ValueError("MVG final planning completion does not match applied projection")
    trace["handoff_bindings"] = {}
    candidate = proposal["manifest_candidate"]
    involved = sorted({
        str(task_id)
        for flow in candidate.get("flows", [])
        if isinstance(flow, dict)
        for task_id in flow.get("task_ids", [])
    })
    readiness = []
    for task_id in involved:
        ok, payload, reason = load_task_readiness(root, task_id)
        readiness.append({
            "task_id": task_id,
            "ready": bool(ok),
            "reason": reason,
            "readiness": payload.get("readiness") if isinstance(payload, dict) else None,
        })
    result: dict[str, Any] = {
        "status": "applied",
        "manifest_path": state["manifest_path"],
        "manifest_sha256": trace["applied_manifest_sha256"],
        "trace_path": trace_path.resolve().relative_to(root.resolve()).as_posix(),
        "planning_complete": validation[FIELD]["planning_complete"],
        FIELD: deepcopy(validation[FIELD]),
        "runtime_verified": False,
        "chapter6_ready": False,
        "handoff_review_required_tasks": involved,
        "handoff_note": "Bind current Chapter 5 readiness for ordinary tasks; actual milestone owners also require the existing manifest-bound milestone handoff.",
        "post_apply_task_readiness": readiness,
    }
    binding = pm._freeze_apply_checkpoint_binding(root, run_dir, state)
    if binding is not None:
        result["_mvg_checkpoint_binding"] = binding
    return trace, result


def _apply_impl(root: Path, *, run_id: str) -> dict[str, Any]:
    run_path, state = pm._load_run(root, run_id)
    pm._require_unblocked_selection(state)
    if state.get("recovery"):
        from _mvg_capability_recovery import assert_epoch
        assert_epoch(root, state)
    run_dir = run_path.parent
    from _planning_apply_journal import create_journal

    journal_path = run_dir / "apply-journal.json"
    if journal_path.is_file():
        return _resume_existing_apply_journal(root, run_path, run_dir, state, run_id, journal_path)
    if state.get("generation_strategy") == "capability-local-selection.v1":
        from _mvg_capability_selection import verify_published_chain
        verify_published_chain(root, run_dir, state)
    proposal = pm.load_json(run_dir / "proposal.json", {})
    validation = pm.validate(root, run_id=run_id)
    if validation.get("status") != "passed":
        raise ValueError("MVG proposal/delta validation is blocked")
    if validation.get("formal_applicable") is not True:
        blockers = ",".join(str(value) for value in validation.get("formal_blockers", []))
        raise ValueError("MVG proposal is structurally valid but not formally applicable: " + (blockers or "unknown_formal_blocker"))
    if validation.get("planning_complete") is not True:
        raise ValueError("MVG final planning completion is blocked")
    if pm.file_sha(root / str(state["capabilities_path"])) != state.get("capabilities_sha256"):
        raise ValueError("selected Capability input changed after MVG planning prepare")
    if not state.get("manifest_path"):
        raise ValueError("MVG apply requires an explicit --manifest destination from prepare")
    from _mvg_planning_boundary import planning_targets

    manifest_path, trace_path = planning_targets(root, run_id, state["manifest_path"])
    candidate = proposal["manifest_candidate"]
    if manifest_path.is_file():
        from update_mvg_baseline import apply_delta
        existing = pm.load_json(manifest_path, {})
        updated = apply_delta(existing, pm.load_json(run_dir / "delta.json", {}), root=root, validate_final=True)
    else:
        errors = pm.validate_manifest(root, candidate, executable=False)
        if errors:
            raise ValueError("initial MVG manifest invalid: " + "; ".join(errors))
        updated = candidate
    trace, result = _build_apply_trace_and_result(
        root, run_dir, state, proposal, validation, manifest_path, trace_path, updated,
    )
    authority = pm.load_json(run_dir / "analysis-input/analysis-index.json", {})["authority_inputs"]
    planning_targets(root, run_id, state["manifest_path"])
    create_journal(
        root, journal_path, {trace_path: trace, manifest_path: updated}, authority, result,
        mutable_json_keys={trace_path: ["handoff_bindings"]},
    )
    return pm._apply_impl(root, run_id=run_id)


def _build_handoff_binding(
    root: Path,
    *,
    canonical_task: str,
    manifest_ref: str,
    expected_manifest_sha: str,
    readiness_path: Path,
    change_plan_path: Path | None,
    out_path: Path | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    from _mvg_obligations import applicable_milestone_plans

    plans = applicable_milestone_plans(root, canonical_task, manifest_ref)
    validated: dict[str, Any] = {}
    binding: dict[str, Any] = {
        "status": "valid",
        "kind": "ordinary",
        "chapter5_readiness_path": readiness_path.relative_to(root).as_posix(),
        "chapter5_readiness_sha256": pm.file_sha(readiness_path),
        "manifest_path": manifest_ref,
        "manifest_sha256": expected_manifest_sha,
    }
    if change_plan_path is None:
        if plans:
            raise ValueError("applicable milestone plan requires a real --change-plan and --out handoff")
        return binding, validated
    if out_path is None:
        raise ValueError("milestone handoff rebind requires --out")
    plan = pm.load_json(change_plan_path, {})
    if str(plan.get("baseline_manifest") or "") != manifest_ref:
        raise ValueError("milestone change plan must name the applied MVG manifest")
    if plans and any(p.resolve() != change_plan_path.resolve() for p in plans):
        raise ValueError("multiple applicable milestone plans require upstream resolution")
    from milestone_incremental_handoff import build_task_handoff, validate_task_handoff

    handoff = build_task_handoff(root, plan_path=change_plan_path, task_id=canonical_task, readiness_path=readiness_path)
    pm.atomic_json(out_path, handoff)
    ok, validation_reason, validated = validate_task_handoff(root, out_path, canonical_task)
    if not ok:
        raise ValueError("rebuilt milestone handoff is invalid: " + validation_reason)
    binding.update(
        kind="milestone",
        path=out_path.relative_to(root).as_posix(),
        sha256=pm.normalized_file_sha(out_path),
        change_plan_path=change_plan_path.relative_to(root).as_posix(),
    )
    return binding, validated


def _rebind_handoff_impl(
    root: Path,
    *,
    run_id: str,
    task_id: str,
    change_plan_path: Path | None,
    out_path: Path | None,
) -> dict[str, Any]:
    run_path, state = pm._load_run(root, run_id)
    from _mvg_planning_boundary import handoff_target, planning_targets

    if out_path is not None:
        out_path = handoff_target(root, run_id, out_path)
    _, trace_path = planning_targets(root, run_id, state.get("manifest_path"))
    if state.get("applied") is not True:
        raise ValueError("MVG handoff rebind requires an applied planning run")
    manifest_ref = str(state.get("manifest_path") or "").strip()
    if not manifest_ref:
        raise ValueError("MVG handoff rebind is missing the applied manifest path")
    manifest_path = pm.repo_path(root, manifest_ref)
    expected_manifest_sha = str(state.get("applied_manifest_sha256") or "")
    if not manifest_path.is_file() or pm.normalized_file_sha(manifest_path) != expected_manifest_sha:
        raise ValueError("applied MVG manifest changed before handoff rebind")
    canonical_task = str(task_id).strip()
    if canonical_task not in {str(value) for value in state.get("involved_task_ids", [])}:
        raise ValueError(f"task {canonical_task} is not involved in this applied MVG planning run")
    from chapter5_semantic_reconciliation import load_task_readiness, readiness_path_for_task

    ready, _payload, reason = load_task_readiness(root, canonical_task)
    if not ready:
        raise ValueError(f"current Chapter 5 readiness is not valid for task {canonical_task}: {reason}")
    readiness_path = readiness_path_for_task(root, canonical_task)
    binding, validated = _build_handoff_binding(
        root, canonical_task=canonical_task, manifest_ref=manifest_ref,
        expected_manifest_sha=expected_manifest_sha, readiness_path=readiness_path,
        change_plan_path=change_plan_path, out_path=out_path,
    )
    trace = pm.load_json(trace_path, {})
    if trace.get("applied_manifest_sha256") != expected_manifest_sha:
        raise ValueError("MVG durable applied trace is missing or stale")
    bindings = dict(trace.get("handoff_bindings") or {})
    bindings[canonical_task] = binding
    trace["handoff_bindings"] = bindings
    pm.atomic_json(trace_path, trace)
    state["handoff_bindings"] = bindings
    pm.atomic_json(run_path, state)
    return {
        "status": "bound", "task_id": canonical_task, "binding_kind": binding["kind"],
        "handoff_path": binding.get("path"), "handoff_sha256": binding.get("sha256"),
        "chapter6_handoff_ready": True, "runtime_verified": False, "handoff": validated,
    }


EXPORTS = ("_apply_impl", "_rebind_handoff_impl")
