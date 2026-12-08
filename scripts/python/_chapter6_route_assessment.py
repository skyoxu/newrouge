"""Evaluate durable evidence and choose the documented route."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any


def _read_route_details(m, root, payload, rec_eval):
    execution_context = m._load_execution_context(root, payload)
    change_scope = m._derive_change_scope(execution_context)
    changed_paths = [str(item or "").strip().replace("\\", "/") for item in list(change_scope.get("changed_paths") or []) if str(item or "").strip()]
    reviewer_anchor_hit = m._changed_paths_hit_reviewer_anchors(changed_paths)
    agent_review = m._load_agent_review(root, payload)
    low_priority_findings = m._load_low_priority_findings(root, payload)

    inspection = payload.get("inspection") if isinstance(payload.get("inspection"), dict) else {}
    failure = inspection.get("failure") if isinstance(inspection.get("failure"), dict) else {}
    latest_summary_signals = payload.get("latest_summary_signals") if isinstance(payload.get("latest_summary_signals"), dict) else {}
    chapter6_hints = dict(payload.get("chapter6_hints") or {}) if isinstance(payload.get("chapter6_hints"), dict) else {}
    candidate_commands = payload.get("candidate_commands") if isinstance(payload.get("candidate_commands"), dict) else {}
    recommended_action = str(payload.get("recommended_action") or "").strip().lower()
    if rec_eval is not None and not rec_eval.get("legacy_a_passthrough") and rec_eval.get("stop_loss_active"):
        sl_blocked = str(rec_eval.get("stop_loss_blocked_by") or "rerun_guard")
        if not str(chapter6_hints.get("blocked_by") or "").strip():
            chapter6_hints["blocked_by"] = sl_blocked
            chapter6_hints["rerun_forbidden"] = True
            if sl_blocked == "llm_retry_stop_loss":
                chapter6_hints["can_go_to_6_8"] = True
                chapter6_hints["can_skip_6_7"] = True
                if not recommended_action or recommended_action in {"none", "continue", "rerun", "inspect"}:
                    recommended_action = "needs-fix-fast"
        else:
            chapter6_hints["rerun_forbidden"] = True
    repo_noise_classification, repo_noise_reason = m._classify_repo_noise(payload)
    six_eight_worthwhile = bool(chapter6_hints.get("can_go_to_6_8")) and recommended_action == "needs-fix-fast" and reviewer_anchor_hit
    full_67_recommended = (
        recommended_action in {"rerun", "fork"}
        and not bool(chapter6_hints.get("rerun_forbidden"))
        and str(chapter6_hints.get("blocked_by") or "").strip().lower() != "artifact_integrity"
        and str(latest_summary_signals.get("reason") or "").strip().lower() != "planned_only_incomplete"
    )
    return SimpleNamespace(
        execution_context=execution_context, changed_paths=changed_paths, reviewer_anchor_hit=reviewer_anchor_hit,
        agent_review=agent_review, low_priority_findings=low_priority_findings, failure=failure,
        latest_summary_signals=latest_summary_signals, chapter6_hints=chapter6_hints,
        candidate_commands=candidate_commands, recommended_action=recommended_action,
        repo_noise_classification=repo_noise_classification, repo_noise_reason=repo_noise_reason,
        six_eight_worthwhile=six_eight_worthwhile, full_67_recommended=full_67_recommended,
    )



def _check_defect_route(m, root, checked, details, fix_through):
    # Evaluate B-route defect routing BEFORE _record_residual_docs so blocked tasks NEVER write technical-debt.md.
    defect_handoff: dict[str, Any] | None = None
    if checked.rec_eval is not None and not checked.rec_eval.get("legacy_a_passthrough"):
        insp_paths_pre = ((checked.payload.get("inspection") or {}).get("paths") or {}) if isinstance(checked.payload.get("inspection"), dict) else {}
        out_dir_pre_rel = str(insp_paths_pre.get("out_dir") or "").strip()
        out_dir_pre = m._resolve_path(root, out_dir_pre_rel) if out_dir_pre_rel else None
        ctx_explicit_paths = (
            [str(p).strip().replace("\\", "/") for p in details.execution_context.get("changed_paths", []) if str(p).strip()]
            if isinstance(details.execution_context.get("changed_paths"), list)
            else []
        )
        scoped_changed_paths = details.changed_paths if root == m.REPO_ROOT.resolve() else ctx_explicit_paths
        defect_handoff = m._defect_handoff(
            root,
            checked.tid_str,
            run_dir=out_dir_pre,
            recovery_result=checked.rec_eval,
            changed_paths=scoped_changed_paths,
            fix_through=fix_through,
        )
        if not defect_handoff.get("local_repair_allowed"):
            forb_list = [str(item).strip() for item in list(checked.payload.get("forbidden_commands") or []) if str(item).strip()]
            for forb_item in [
                "Chapter 6 RED/GREEN/REFACTOR",
                str(details.candidate_commands.get("resume") or "").strip(),
                str(details.candidate_commands.get("fork") or "").strip(),
                str(details.candidate_commands.get("rerun") or "").strip(),
                str(details.candidate_commands.get("needs_fix_fast") or "").strip(),
            ]:
                if forb_item and forb_item not in forb_list:
                    forb_list.append(forb_item)
            blocked_route_payload = {
                "task_id": str(checked.payload.get("task_id") or checked.tid_str).strip(),
                "run_id": str(checked.payload.get("run_id") or "").strip(),
                "preferred_lane": "return-to-owning-stage",
                "recommended_command": str(
                    (defect_handoff.get("governed_handoff") or {}).get("entrypoint_command") or ""
                ),
                "forbidden_commands": forb_list,
                "reviewer_anchor_hit": details.reviewer_anchor_hit,
                "changed_paths": details.changed_paths,
                "six_eight_worthwhile": False,
                "full_67_recommended": False,
                "repo_noise_classification": details.repo_noise_classification,
                "repo_noise_reason": details.repo_noise_reason,
                "recommended_action": "return-to-owning-stage",
                "recommended_action_why": str(
                    defect_handoff.get("classification_rationale") or defect_handoff.get("reason") or ""
                ),
                "latest_reason": str(defect_handoff.get("reason") or details.latest_summary_signals.get("reason") or "").strip(),
                "chapter6_next_action": "return-to-owning-stage",
                "blocked_by": "b_route_defect_routing",
                "diagnostic_blocked_by": "b_route_defect_routing",
                "reason_code": defect_handoff.get("reason_code"),
                "return_stage": defect_handoff.get("return_stage"),
                "resume_ref": defect_handoff.get("resume_ref"),
                "chapter5_readiness": checked.readiness,
                "chapter5_readiness_reason": checked.readiness_reason,
                "execution_allowed": False,
                "residual_recording": {"eligible": False, "reason": "blocked_by_b_route_defect_routing", "performed": False, "register_path": "", "register_status": ""},
                "b_route_recovery": checked.rec_eval,
                "b_route_defect_routing": defect_handoff,
                "runtime_verified": False,
                "default_b_enabled": False,
            }
            return defect_handoff, (3, blocked_route_payload)
    return defect_handoff, None



def _select_route_lane(m, root, payload, details, fix_through, effective_record_residual):
    residual_eligible, residual_reason = m._residual_reason_from_agent_review(
        details.agent_review,
        fix_through=fix_through,
    )
    residual_recording: dict[str, Any] = {
        "eligible": residual_eligible,
        "reason": residual_reason,
        "performed": False,
        "register_path": "",
        "register_status": "",
    }

    preferred_lane = "inspect-first"
    recommended_command = str(payload.get("recommended_command") or "").strip() or str(details.candidate_commands.get("inspect") or "").strip()

    if details.repo_noise_classification == "repo-noise":
        preferred_lane = "repo-noise-stop"
        recommended_command = str(details.candidate_commands.get("inspect") or recommended_command)
    elif str(details.chapter6_hints.get("blocked_by") or "").strip().lower() == "artifact_integrity":
        preferred_lane = "inspect-first"
        recommended_command = str(details.candidate_commands.get("rerun") or recommended_command)
    elif (
        str(details.failure.get("code") or "").strip().lower() == "step-failed"
        and str(details.chapter6_hints.get("blocked_by") or "").strip().lower() != "llm_retry_stop_loss"
    ) or str(details.chapter6_hints.get("blocked_by") or "").strip().lower() in {
        "deterministic_failure",
        "sc_test_retry_stop_loss",
        "waste_signals",
    }:
        preferred_lane = "fix-deterministic"
    elif details.six_eight_worthwhile:
        preferred_lane = "run-6.8"
        recommended_command = str(details.candidate_commands.get("needs_fix_fast") or recommended_command)
    elif effective_record_residual and residual_eligible:
        residual_recording = m._record_residual_docs(root=root, payload=payload, low_priority_findings=details.low_priority_findings)
        preferred_lane = "record-residual"
        recommended_command = str(details.candidate_commands.get("inspect") or recommended_command)
    elif details.full_67_recommended:
        preferred_lane = "run-6.7"
        recommended_command = str(details.candidate_commands.get("rerun") or recommended_command)
    return preferred_lane, recommended_command, residual_recording



def _route_result(
    checked, details, defect_handoff, preferred_lane, recommended_command, residual_recording,
):
    route_payload = {
        "task_id": str(checked.payload.get("task_id") or "").strip(),
        "run_id": str(checked.payload.get("run_id") or "").strip(),
        "preferred_lane": preferred_lane,
        "recommended_command": recommended_command or "n/a",
        "forbidden_commands": [str(item).strip() for item in list(checked.payload.get("forbidden_commands") or []) if str(item).strip()],
        "reviewer_anchor_hit": details.reviewer_anchor_hit,
        "changed_paths": details.changed_paths,
        "six_eight_worthwhile": details.six_eight_worthwhile,
        "full_67_recommended": details.full_67_recommended,
        "repo_noise_classification": details.repo_noise_classification,
        "repo_noise_reason": details.repo_noise_reason,
        "recommended_action": details.recommended_action or "none",
        "recommended_action_why": str(checked.payload.get("recommended_action_why") or "").strip(),
        "latest_reason": str(details.latest_summary_signals.get("reason") or "").strip(),
        "chapter6_next_action": str(details.chapter6_hints.get("next_action") or "").strip(),
        "blocked_by": (
            "chapter5_readiness"
            if not checked.readiness_ok
            else str(details.chapter6_hints.get("blocked_by") or "").strip()
        ),
        "diagnostic_blocked_by": str(details.chapter6_hints.get("blocked_by") or "").strip(),
        "chapter5_readiness": checked.readiness,
        "chapter5_readiness_reason": checked.readiness_reason,
        "execution_allowed": bool(checked.readiness_ok),
        "residual_recording": residual_recording,
    }
    if not checked.readiness_ok:
        route_payload["forbidden_commands"] = sorted(set(
            route_payload["forbidden_commands"] + ["Chapter 6 RED/GREEN/REFACTOR", "new Review run"]
        ))
    if checked.rec_eval is not None and not checked.rec_eval.get("legacy_a_passthrough"):
        route_payload["b_route_recovery"] = checked.rec_eval
        route_payload["b_route_defect_routing"] = defect_handoff
        route_payload["runtime_verified"] = False
        route_payload["default_b_enabled"] = False
        if checked.rec_eval.get("stop_loss_active"):
            sl_blocked = str(checked.rec_eval.get("stop_loss_blocked_by") or "rerun_guard")
            if not str(route_payload.get("blocked_by") or "").strip():
                route_payload["blocked_by"] = sl_blocked
            route_payload["full_67_recommended"] = False
            if route_payload["preferred_lane"] == "run-6.7":
                route_payload["preferred_lane"] = (
                    "fix-deterministic"
                    if sl_blocked in {"sc_test_retry_stop_loss", "waste_signals"}
                    else "inspect-first"
                )
            rerun_cmd = str(details.candidate_commands.get("rerun") or "").strip()
            if rerun_cmd and rerun_cmd not in route_payload["forbidden_commands"]:
                route_payload["forbidden_commands"].append(rerun_cmd)
    return 0, route_payload
