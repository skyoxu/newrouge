"""Defect routing defect implementation repair."""

from __future__ import annotations


def _format_implementation_repair(_owner, state, _finish):
    plan_refs = _owner.deepcopy((state.gate_res or {}).get("plan_refs") or state.rec_res.get("plan_refs") or [])
    binding_refs = _owner.deepcopy((state.gate_res or {}).get("binding_refs") or state.rec_res.get("binding_refs") or [])
    rationale = (
        "Pure implementation defect: gameplay definitions, production contracts, state ownership, "
        "handoff/binding design, Task definition projection, and verification obligations are unchanged; "
        "reusing committed 3B adoption, Stage-5 bindings, and valid Chapter 5 readiness without rerunning 3A/3B."
    )
    return _finish(
        {
            "schema_version": _owner.SCHEMA,
            "ok": True,
            "task_id": state.validated_tid,
            "route": str(state.rec_res.get("route") or "B"),
            "legacy_a_passthrough": False,
            "defect_class": "pure_implementation",
            "action": "local_repair",
            "local_repair_allowed": True,
            "reruns_3a_3b": False,
            "owning_stage": None,
            "return_stage": "6" if state.durable_info["recurrence_detected"] else None,
            "reason_code": _owner.codec.ReasonCode.OK.value,
            "reason": (
                "pure_implementation_recurring_local_repair"
                if state.durable_info["recurrence_detected"]
                else "pure_implementation_local_repair_admitted"
            ),
            "classification_rationale": rationale,
            "implemented_paths": state.impl_paths,
            "input_set_digest": state.rec_res.get("input_set_digest"),
            "applicable_set_digest": _owner._defect_applicable_set_digest(state.rec_res),
            "scope_ids": list(state.rec_res.get("scope_ids") or []),
            "plan_refs": plan_refs,
            "binding_refs": binding_refs,
            "applicable_flow_closure": list(state.obligations["applicable_flow_ids"]),
            "readiness_path": (state.gate_res or {}).get("readiness_path"),
            "reconciliation_path": (state.gate_res or {}).get("reconciliation_path"),
            "requires_chapter6_reverification": bool(state.rec_res.get("requires_chapter6_reverification")),
            "old_done_covers_new_obligations": False,
            "required_local_self_checks": state.required_self_checks,
            "required_applicable_regressions": state.required_regressions,
            "diagnostics": [],
            "governed_handoff": None,
            "delta_governance": None,
            "upstream_reuse": {
                "upstream_reused": True,
                "reused_artifacts": state.reused_artifacts,
                "reruns_3a_3b": False,
            },
            "recurrence_analysis": {
                **state.recurrence_analysis,
                "return_stage": "6" if state.durable_info["recurrence_detected"] else None,
            },
            "verification_breakdown": state.verification_breakdown,
            "needs_fix_policy": state.needs_fix_eval,
            "metrics": state.metrics_base,
            "report_path": None,
        }
    )
