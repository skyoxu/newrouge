"""Defect routing defect governed handoff."""

from __future__ import annotations

from typing import Any


def _format_governed_defect_handoff(_owner, state, _finish):
    owning_stage = _owner._earliest_stage(state.def_stages, default="4") or "4"
    diags: list[dict[str, Any]] = []
    if state.delta_gov is not None and not state.delta_gov["ok"]:
        diags.extend(state.delta_gov["diagnostics"])
    first_ref = (state.def_paths[0] if state.def_paths else None) or state.delta_rel or state.defect_rel
    diags.append(
        _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=state.entity_id,
            expected={"pure_implementation_only": True, "owning_stage": owning_stage, "return_stage": owning_stage},
            actual={
                "definition_paths": state.def_paths,
                "gap_categories": sorted(set(state.gap_categories)),
                "owning_stage": owning_stage,
                "return_stage": owning_stage,
            },
            resume_ref=first_ref,
        )
    )
    inv_bindings = (
        list(state.delta_gov.get("invalidated_bindings") or [])
        if isinstance(state.delta_gov, dict)
        else [str(r.get("path")) for r in (state.gate_res or {}).get("binding_refs", []) if isinstance(r, dict) and r.get("path")]
    )
    inv_tasks = (
        list(state.delta_gov.get("invalidated_readiness_tasks") or [])
        if isinstance(state.delta_gov, dict)
        else [state.validated_tid]
    )
    delta_failed = bool(state.delta_gov is not None and not state.delta_gov["ok"])
    return _finish(
        {
            "schema_version": _owner.SCHEMA,
            "ok": False,
            "task_id": state.validated_tid,
            "route": str(state.rec_res.get("route") or "B"),
            "legacy_a_passthrough": False,
            "defect_class": "delta_governance_rejected" if delta_failed else "definition_or_contract_change",
            "action": "return_to_owning_stage",
            "local_repair_allowed": False,
            "reruns_3a_3b": False,
            "owning_stage": owning_stage,
            "return_stage": owning_stage,
            "reason_code": str(diags[0]["reason_code"]),
            "reason": (
                "repair_delta_governance_rejected"
                if delta_failed
                else f"definition_or_contract_change:return_stage={owning_stage}"
            ),
            "classification_rationale": (
                f"Defect touches governed definitions/contracts/bindings/obligations owned by stage {owning_stage}; "
                "local Chapter 6 repair is forbidden and routed via governed handoff."
            ),
            "diagnostics": diags,
            "governed_handoff": _owner._build_handoff(
                task_id=state.validated_tid,
                owning_stage=owning_stage,
                resume_ref=first_ref,
                affected_paths=state.def_paths or state.cand_paths,
                gap_categories=state.gap_categories,
                disguise_violations=[],
                invalidated_bindings=inv_bindings,
                invalidated_readiness_tasks=inv_tasks,
                gate_res=state.gate_res,
            ),
            "delta_governance": state.delta_gov,
            "upstream_reuse": {
                "upstream_reused": False,
                "reused_artifacts": [],
            },
            "recurrence_analysis": {**state.recurrence_analysis, "return_stage": owning_stage},
            "verification_breakdown": state.verification_breakdown,
            "needs_fix_policy": state.needs_fix_eval,
            "metrics": state.metrics_base,
            "report_path": None,
        }
    )
