"""Apply governed recovery and stop-loss decisions."""

from __future__ import annotations


def _apply_resume_policy(m, repo_root, resolved_task_id, out_dir_rel, recommendation_only,
                         recovered_from_durable, inspection_rc, payload, candidate_commands):
    if resolved_task_id:
        run_dir_path = m._resolve_path(repo_root, out_dir_rel) if out_dir_rel else None
        rec_eval = m._evaluate_resume_recovery(
            repo_root, resolved_task_id, recommendation_only, run_dir=run_dir_path
        )
        if not rec_eval.get("legacy_a_passthrough"):
            payload["b_route_recovery"] = rec_eval
            defect_handoff = m._build_defect_handoff(
                repo_root,
                resolved_task_id,
                run_dir=run_dir_path,
                recovery_result=rec_eval,
            )
            payload["b_route_defect_routing"] = defect_handoff
            payload["runtime_verified"] = False
            payload["default_b_enabled"] = False
            is_disguised_defect = defect_handoff.get("defect_class") == "disguised_definition_change"
            if is_disguised_defect or (rec_eval.get("ok") and not defect_handoff.get("local_repair_allowed")):
                return _route_defect(payload, candidate_commands, defect_handoff)
            if not rec_eval.get("ok"):
                return _block_recovery(m, payload, candidate_commands, rec_eval)
            if rec_eval.get("stop_loss_active"):
                _attach_stop_loss(payload, candidate_commands, rec_eval)
        elif recovered_from_durable and rec_eval.get("stop_loss_active"):
            sl_blocked = str(rec_eval.get("stop_loss_blocked_by") or "rerun_guard")
            hints_copy = dict(payload.get("chapter6_hints") or {})
            if not str(hints_copy.get("blocked_by") or "").strip():
                hints_copy["blocked_by"] = sl_blocked
                hints_copy["rerun_forbidden"] = True
                payload["chapter6_hints"] = hints_copy
    return inspection_rc


def _route_defect(payload, candidate_commands, defect_handoff):
    forb_cmds = list(payload.get("forbidden_commands") or [])
    for k in ("resume", "fork", "rerun", "needs_fix_fast"):
        cval = str(candidate_commands.get(k) or "").strip()
        if cval and cval not in forb_cmds:
            forb_cmds.append(cval)
    payload["recommended_action"] = "return-to-owning-stage"
    payload["recommended_command"] = str(
        (defect_handoff.get("governed_handoff") or {}).get("entrypoint_command") or ""
    )
    payload["forbidden_commands"] = forb_cmds
    payload["execution_allowed"] = False
    payload["blocked_by"] = "b_route_defect_routing"
    payload["reason_code"] = defect_handoff.get("reason_code")
    payload["return_stage"] = defect_handoff.get("return_stage")
    payload["resume_ref"] = defect_handoff.get("resume_ref")
    payload["recommended_action_why"] = str(
        defect_handoff.get("classification_rationale") or defect_handoff.get("reason") or "blocked"
    )
    payload["decision_basis"] = "b-route-defect-routing"
    payload["recommendation_source"] = "b-route-defect-routing"
    payload["recommendation_reason"] = str(defect_handoff.get("reason") or "blocked")
    payload["blocking_signals"] = list(payload.get("blocking_signals") or []) + [
        f"b_route_defect_routing.reason_code={defect_handoff.get('reason_code')}",
        f"b_route_defect_routing.return_stage={defect_handoff.get('return_stage')}",
    ]
    hints_copy = dict(payload.get("chapter6_hints") or {})
    hints_copy["next_action"] = "return-to-owning-stage"
    hints_copy["blocked_by"] = "b_route_defect_routing"
    hints_copy["can_skip_6_7"] = False
    hints_copy["can_go_to_6_8"] = False
    hints_copy["rerun_forbidden"] = True
    payload["chapter6_hints"] = hints_copy
    return 2



def _block_recovery(m, payload, candidate_commands, rec_eval):
    forb_cmds = list(payload.get("forbidden_commands") or [])
    for k in ("resume", "fork", "rerun", "needs_fix_fast"):
        cval = str(candidate_commands.get(k) or "").strip()
        if cval and cval not in forb_cmds:
            forb_cmds.append(cval)
    payload["recommended_action"] = "blocked-by-b-route-gate"
    payload["recommended_command"] = ""
    payload["forbidden_commands"] = forb_cmds
    payload["execution_allowed"] = False
    payload["blocked_by"] = "b_route_chapter6_gate"
    payload["reason_code"] = rec_eval.get("reason_code")
    payload["return_stage"] = rec_eval.get("return_stage")
    payload["resume_ref"] = rec_eval.get("resume_ref")
    payload["recommended_action_why"] = m._ch6_recovery.format_recovery_block_message("resume-task", rec_eval)
    payload["decision_basis"] = "b-route-chapter6-recovery"
    payload["recommendation_source"] = "b-route-chapter6-recovery"
    payload["recommendation_reason"] = str(rec_eval.get("reason") or "blocked")
    payload["blocking_signals"] = list(payload.get("blocking_signals") or []) + [
        f"b_route_recovery.reason_code={rec_eval.get('reason_code')}",
        f"b_route_recovery.return_stage={rec_eval.get('return_stage')}",
    ]
    hints_copy = dict(payload.get("chapter6_hints") or {})
    hints_copy["next_action"] = "blocked-by-b-route-gate"
    hints_copy["blocked_by"] = "b_route_chapter6_gate"
    hints_copy["can_skip_6_7"] = False
    hints_copy["can_go_to_6_8"] = False
    hints_copy["rerun_forbidden"] = True
    payload["chapter6_hints"] = hints_copy
    return 2



def _attach_stop_loss(payload, candidate_commands, rec_eval):
    sl_blocked = str(rec_eval.get("stop_loss_blocked_by") or "rerun_guard")
    hints_copy = dict(payload.get("chapter6_hints") or {})
    if not str(hints_copy.get("blocked_by") or "").strip():
        hints_copy["blocked_by"] = sl_blocked
        hints_copy["rerun_forbidden"] = True
        if sl_blocked == "llm_retry_stop_loss":
            hints_copy["next_action"] = "needs-fix-fast"
            hints_copy["can_go_to_6_8"] = True
            hints_copy["can_skip_6_7"] = True
        elif sl_blocked in {"sc_test_retry_stop_loss", "waste_signals"}:
            hints_copy["next_action"] = "fix-and-resume"
        else:
            hints_copy["next_action"] = "inspect"
        payload["chapter6_hints"] = hints_copy
    payload["blocking_signals"] = list(payload.get("blocking_signals") or []) + [
        f"durable_stop_loss.blocked_by={sl_blocked}",
        f"durable_stop_loss.reason={rec_eval.get('stop_loss_reason')}",
    ]
    rerun_cmd = str(candidate_commands.get("rerun") or "").strip()
    if rerun_cmd and rerun_cmd not in payload["forbidden_commands"]:
        payload["forbidden_commands"] = list(payload["forbidden_commands"]) + [rerun_cmd]
