"""Defect routing governed handoff."""

from __future__ import annotations

from typing import Any


def _build_handoff(
    _owner, *, task_id: int | None, owning_stage: str, resume_ref: str | None,
    affected_paths: list[str], gap_categories: list[str], disguise_violations: list[str],
    invalidated_bindings: list[str], invalidated_readiness_tasks: list[int],
    gate_res: dict[str, Any] | None,
) -> dict[str, Any]:
    cmd = _owner._OWNING_STAGE_COMMANDS.get(owning_stage, _owner._OWNING_STAGE_COMMANDS["5"])
    if task_id is not None and owning_stage == "5":
        cmd = f"py -3 -B scripts/python/dev_cli.py b-route-chapter5-readiness --stage reconcile --task-id {task_id} --root ."
    elif owning_stage == "3C" and isinstance(gate_res, dict):
        plans = gate_res.get("plan_refs") or []
        scopes = gate_res.get("scope_ids") or []
        if plans and isinstance(plans[0], dict) and plans[0].get("entity_id"):
            cmd = cmd.replace("<plan-id>", str(plans[0]["entity_id"]))
        if scopes:
            cmd = cmd.replace("<scope-id>", str(scopes[0]))
    return {
        "schema_version": _owner.DEFECT_REPORT_SCHEMA,
        "owning_stage": owning_stage,
        "return_stage": owning_stage,
        "resume_ref": resume_ref,
        "entrypoint_command": cmd,
        "affected_paths": sorted(set(affected_paths)),
        "gap_categories": sorted(set(gap_categories)),
        "disguise_violations": sorted(set(disguise_violations)),
        "invalidated_bindings": sorted(set(invalidated_bindings)),
        "invalidated_readiness_tasks": sorted(set(invalidated_readiness_tasks)),
        "auto_reruns_upstream": False,
        **_owner.INVARIANT_FLAGS,
    }
