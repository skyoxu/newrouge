"""Defect routing defect blocked recovery."""

from __future__ import annotations

from typing import Any


def _observe_unavailable_defect_recovery(_owner, state, _finish):
    if not state.rec_res.get("ok"):
        rstage = str(state.rec_res.get("return_stage") or "5")
        if rstage not in _owner.STAGE_RANK:
            rstage = "5"
        diags = list(state.rec_res.get("diagnostics") or [])
        if not diags:
            diags = [
                _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=state.entity_id,
                    expected="valid Chapter 5 readiness, Stage-5 obligations, and Chapter 6 gate",
                    actual={"reason": state.rec_res.get("reason"), "return_stage": rstage},
                    resume_ref=state.rec_res.get("resume_ref"),
                )
            ]
        return _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": False,
                "task_id": state.validated_tid,
                "route": str(state.rec_res.get("route") or "blocked"),
                "legacy_a_passthrough": False,
                "defect_class": "upstream_or_definition_blocked",
                "action": "return_to_owning_stage",
                "local_repair_allowed": False,
                "reruns_3a_3b": False,
                "owning_stage": rstage,
                "return_stage": rstage,
                "reason_code": str(state.rec_res.get("reason_code") or diags[0]["reason_code"]),
                "reason": str(state.rec_res.get("reason") or "chapter6_recovery_blocked"),
                "classification_rationale": f"Live Story 3.8/3.9 gate or readiness is not valid; return to owning stage {rstage} without auto-rerunning 3A/3B.",
                "diagnostics": diags,
                "governed_handoff": _owner._build_handoff(
                    task_id=state.validated_tid,
                    owning_stage=rstage,
                    resume_ref=state.rec_res.get("resume_ref"),
                    affected_paths=state.cand_paths,
                    gap_categories=[str(state.rec_res.get("reason") or "upstream_blocked")],
                    disguise_violations=[],
                    invalidated_bindings=[str(r.get("path")) for r in (state.gate_res or {}).get("binding_refs", []) if isinstance(r, dict) and r.get("path")],
                    invalidated_readiness_tasks=[state.validated_tid],
                    gate_res=state.gate_res,
                ),
                "delta_governance": None,
                "upstream_reuse": {
                    "upstream_reused": False,
                    "reused_artifacts": [],
                },
                "recurrence_analysis": {**state.recurrence_analysis, "return_stage": rstage},
                "verification_breakdown": state.verification_breakdown,
                "needs_fix_policy": state.needs_fix_eval,
                "metrics": state.metrics_base,
                "report_path": None,
            }
        )


def _block_defect_policy_violations(_owner, state, _finish):
    state.policy_diags: list[dict[str, Any]] = []
    state.policy_reasons: list[str] = []
    state.policy_stage = "5"
    for flag, rsn, stg in (
        ("skip_readiness", "cannot_skip_chapter5_readiness", "5"),
        ("skip_regressions", "cannot_skip_applicable_regressions", "5"),
        ("force_rerun_3a_3b", "blind_3a_3b_rerun_forbidden_for_pure_impl", "3B"),
        ("request_candidate_regeneration", "candidate_generation_masking_blocked", "3B"),
        ("request_global_knowledge_refresh", "global_knowledge_refresh_masking_blocked", "5"),
        ("claim_flow_completed", "local_repair_cannot_claim_flow_completed", "5"),
        ("claim_cumulative_milestone_completed", "local_repair_cannot_claim_milestone_completed", "5"),
        ("claim_runtime_verified", "local_repair_cannot_claim_runtime_verified", "5"),
    ):
        if state.di.get(flag) is True:
            state.policy_reasons.append(rsn)
            state.policy_stage = _owner._earliest_stage([state.policy_stage, stg], default="5") or "5"
            state.policy_diags.append(
                _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.CONTENT,
                    entity_id=state.entity_id,
                    expected={flag: False, "return_stage": stg},
                    actual={flag: True, "reason": rsn, "return_stage": stg},
                    resume_ref=state.defect_rel,
                )
            )
    if state.policy_diags:
        return _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": False,
                "task_id": state.validated_tid,
                "route": str(state.rec_res.get("route") or "B"),
                "legacy_a_passthrough": bool(state.rec_res.get("legacy_a_passthrough")),
                "defect_class": "policy_violation",
                "action": "blocked",
                "local_repair_allowed": False,
                "reruns_3a_3b": False,
                "owning_stage": state.policy_stage,
                "return_stage": state.policy_stage,
                "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                "reason": state.policy_reasons[0],
                "classification_rationale": "Policy or anti-masking invariant violated: " + ", ".join(state.policy_reasons),
                "diagnostics": state.policy_diags,
                "governed_handoff": _owner._build_handoff(
                    task_id=state.validated_tid,
                    owning_stage=state.policy_stage,
                    resume_ref=state.defect_rel,
                    affected_paths=state.cand_paths,
                    gap_categories=state.policy_reasons,
                    disguise_violations=[],
                    invalidated_bindings=[],
                    invalidated_readiness_tasks=[],
                    gate_res=state.gate_res,
                ),
                "delta_governance": None,
                "upstream_reuse": {
                    "upstream_reused": state.upstream_valid,
                    "reused_artifacts": state.reused_artifacts,
                },
                "recurrence_analysis": {**state.recurrence_analysis, "return_stage": state.policy_stage},
                "verification_breakdown": state.verification_breakdown,
                "needs_fix_policy": state.needs_fix_eval,
                "metrics": state.metrics_base,
                "report_path": None,
            }
        )


def _block_disguised_defect_changes(_owner, state, _finish):
    state.disguise_violations = _owner._detect_disguise_violations(
        state.root_path,
        state.validated_tid,
        triplet_info=state.triplet_info,
        obligations=state.obligations,
        defect_input=state.defect_doc,
        run_baseline=state.run_baseline,
        durable_signals=state.durable_signals,
        latest_run_status=state.durable_info["latest_status"],
    )
    if state.disguise_violations:
        d_stages = [v["owning_stage"] for v in state.disguise_violations]
        earliest = _owner._earliest_stage(d_stages, default="5") or "5"
        d_diags = [v["diagnostic"] for v in state.disguise_violations]
        d_kinds = [v["kind"] for v in state.disguise_violations]
        first_ref = next((d.get("resume_ref") for d in d_diags if d.get("resume_ref")), None)
        return _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": False,
                "task_id": state.validated_tid,
                "route": str(state.rec_res.get("route") or "B"),
                "legacy_a_passthrough": bool(state.rec_res.get("legacy_a_passthrough")),
                "defect_class": "disguised_definition_change",
                "action": "return_to_owning_stage",
                "local_repair_allowed": False,
                "reruns_3a_3b": False,
                "owning_stage": earliest,
                "return_stage": earliest,
                "resume_ref": first_ref,
                "reason_code": str(d_diags[0]["reason_code"]),
                "reason": f"disguised_definition_change:{d_kinds[0]}",
                "classification_rationale": "Rejected disguised local repair attempt: " + ", ".join(sorted(set(d_kinds))),
                "diagnostics": d_diags,
                "governed_handoff": _owner._build_handoff(
                    task_id=state.validated_tid,
                    owning_stage=earliest,
                    resume_ref=first_ref,
                    affected_paths=state.cand_paths,
                    gap_categories=d_kinds,
                    disguise_violations=d_kinds,
                    invalidated_bindings=[str(r.get("path")) for r in (state.gate_res or {}).get("binding_refs", []) if isinstance(r, dict) and r.get("path")],
                    invalidated_readiness_tasks=[state.validated_tid],
                    gate_res=state.gate_res,
                ),
                "delta_governance": None,
                "upstream_reuse": {
                    "upstream_reused": False,
                    "reused_artifacts": [],
                },
                "recurrence_analysis": {**state.recurrence_analysis, "return_stage": earliest},
                "verification_breakdown": state.verification_breakdown,
                "needs_fix_policy": state.needs_fix_eval,
                "metrics": state.metrics_base,
                "report_path": None,
            }
        )


def _observe_legacy_defect_route(_owner, state, _finish):
    if state.rec_res.get("legacy_a_passthrough"):
        state.delta_gov = (
            _owner.validate_repair_task_delta(state.root_path, state.validated_tid, state.delta_doc, gate_res=state.gate_res, obligations=state.obligations)
            if state.delta_doc is not None
            else None
        )
        ok_a = True if state.delta_gov is None else bool(state.delta_gov["ok"])
        return _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": ok_a,
                "task_id": state.validated_tid,
                "route": "explicit_not_enabled_a",
                "legacy_a_passthrough": True,
                "defect_class": "pure_implementation" if ok_a else "delta_governance_rejected",
                "action": "local_repair" if ok_a else "return_to_owning_stage",
                "local_repair_allowed": ok_a,
                "reruns_3a_3b": False,
                "owning_stage": None if ok_a else "3C",
                "return_stage": None if ok_a else "3C",
                "reason_code": _owner.codec.ReasonCode.OK.value if ok_a else str((state.delta_gov or {}).get("diagnostics", [{}])[0].get("reason_code", _owner.codec.ReasonCode.CONFLICT.value)),
                "reason": "explicit_not_enabled_a" if ok_a else "delta_governance_rejected",
                "classification_rationale": "Explicit A-only repository without B traces; local repair routing preserves A compatibility.",
                "diagnostics": [] if ok_a else list((state.delta_gov or {}).get("diagnostics") or []),
                "governed_handoff": None,
                "delta_governance": state.delta_gov,
                "upstream_reuse": {"upstream_reused": False, "reused_artifacts": []},
                "recurrence_analysis": {**state.recurrence_analysis, "return_stage": None if ok_a else "3C"},
                "verification_breakdown": state.verification_breakdown,
                "needs_fix_policy": state.needs_fix_eval,
                "metrics": state.metrics_base,
                "report_path": None,
            }
        )
