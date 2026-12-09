"""Assemble a resume decision and its supporting evidence."""

from __future__ import annotations

import _resume_task_recovery as _recovery
from pathlib import Path
from typing import Any
from types import SimpleNamespace


def _inspect_resume_inputs(m, repo_root, task_id, latest, run_id, recommendation_only, active_task):
    recovered_from_durable = False
    try:
        inspection_rc, inspection = m.inspect_run_artifacts(
            repo_root=repo_root,
            latest=latest,
            kind="pipeline",
            task_id=task_id,
            run_id=run_id,
        )
    except FileNotFoundError:
        durable_pre = m._ch6_recovery.scan_durable_recovery_signals(repo_root, task_id) if task_id else {}
        if int(durable_pre.get("durable_run_count") or 0) > 0:
            inspection_rc, inspection = m._durable_fallback_inspection(repo_root, task_id, durable_pre)
            recovered_from_durable = True
        elif task_id:
            rec_pre = m._evaluate_resume_recovery(repo_root, task_id, recommendation_only)
            if not rec_pre.get("legacy_a_passthrough") and not rec_pre.get("ok"):
                return 2, None, False, _blocked_resume_payload(m, repo_root, task_id, latest, run_id, active_task, rec_pre)
            raise
        else:
            raise
    return inspection_rc, inspection, recovered_from_durable, None


def _blocked_resume_payload(m, repo_root, task_id, latest, run_id, active_task, rec_pre):
    defect_handoff = m._build_defect_handoff(
        repo_root,
        task_id,
        recovery_result=rec_pre,
    )
    cmds = m._candidate_commands(task_id, latest)
    forb = [c for c in (cmds.get("resume"), cmds.get("fork"), cmds.get("rerun"), cmds.get("needs_fix_fast")) if c]
    return {
        "task_id": task_id,
        "run_id": run_id,
        "recommended_action": "blocked-by-b-route-gate",
        "recommended_action_why": m._ch6_recovery.format_recovery_block_message("resume-task", rec_pre),
        "decision_basis": "b-route-chapter6-recovery",
        "blocking_signals": [f"b_route_recovery.reason_code={rec_pre.get('reason_code')}", f"b_route_recovery.return_stage={rec_pre.get('return_stage')}"],
        "recommendation_source": "b-route-chapter6-recovery",
        "recommendation_reason": str(rec_pre.get("reason") or "blocked"),
        "candidate_commands": cmds,
        "recommended_command": "",
        "forbidden_commands": forb,
        "execution_allowed": False,
        "blocked_by": "b_route_chapter6_gate",
        "reason_code": rec_pre.get("reason_code"),
        "return_stage": rec_pre.get("return_stage"),
        "resume_ref": rec_pre.get("resume_ref"),
        "b_route_recovery": rec_pre,
        "b_route_defect_routing": defect_handoff,
        "runtime_verified": False,
        "default_b_enabled": False,
        "inspection_exit_code": 2,
        "inspection": {"status": "blocked", "failure": {"code": "b-route-gate-blocked", "message": str(rec_pre.get("reason") or "blocked")}, "paths": {}},
        "approval": {},
        "recent_failure_summary": {},
        "latest_summary_signals": {"reason": str(rec_pre.get("reason") or "blocked"), "run_type": "", "reuse_mode": "", "artifact_integrity_kind": "", "diagnostics_keys": []},
        "chapter6_hints": {"next_action": "blocked-by-b-route-gate", "can_skip_6_7": False, "can_go_to_6_8": False, "blocked_by": "b_route_chapter6_gate", "rerun_forbidden": True, "rerun_override_flag": ""},
        "related_execution_plans": [],
        "latest_execution_plan": "",
        "related_decision_logs": [],
        "latest_decision_log": "",
        "agent_review": {"path": "", "review_verdict": "", "recommended_action": "", "summary": ""},
        "active_task": m._normalized_active_task_snapshot(active_task, inspection_latest=""),
    }



def _read_resume_signals(m, repo_root, task_id, run_id, inspection):
    resolved_task_id = str(inspection.get("task_id") or task_id or "").strip()
    resolved_run_id = str(inspection.get("run_id") or run_id or "").strip()
    latest_rel = str(((inspection.get("paths") or {}).get("latest")) or "").strip()
    out_dir_rel = str(((inspection.get("paths") or {}).get("out_dir")) or "").strip()
    active_task = m._load_active_task(repo_root, resolved_task_id)
    agent_review = m._load_optional_agent_review(repo_root, out_dir_rel)
    pipeline_summary = m._load_pipeline_summary_from_inspection(repo_root, inspection)
    inspection_latest_summary = inspection.get("latest_summary_signals") if isinstance(inspection.get("latest_summary_signals"), dict) else {}
    recent_failure_summary = inspection.get("recent_failure_summary") if isinstance(inspection.get("recent_failure_summary"), dict) else {}
    latest_reason = str(inspection_latest_summary.get("reason") or "").strip()
    latest_run_type = str(inspection_latest_summary.get("run_type") or "").strip()
    latest_reuse_mode = str(inspection_latest_summary.get("reuse_mode") or "").strip()
    latest_diagnostics_keys = [
        str(item).strip()
        for item in list(inspection_latest_summary.get("diagnostics_keys") or [])
        if str(item).strip()
    ]
    latest_artifact_integrity_kind = str(inspection_latest_summary.get("artifact_integrity_kind") or "").strip()
    if latest_rel and (
        not latest_reason
        or not latest_run_type
        or not latest_reuse_mode
        or not latest_diagnostics_keys
        or not latest_artifact_integrity_kind
    ):
        latest_path = m._resolve_path(repo_root, latest_rel)
        if latest_path.exists():
            try:
                latest_payload = m._read_json(latest_path)
            except Exception:
                latest_payload = {}
            latest_reason = latest_reason or str(latest_payload.get("reason") or "").strip()
            latest_run_type = latest_run_type or str(latest_payload.get("run_type") or "").strip()
            latest_reuse_mode = latest_reuse_mode or str(latest_payload.get("reuse_mode") or "").strip()
            latest_diagnostics = latest_payload.get("diagnostics") if isinstance(latest_payload.get("diagnostics"), dict) else {}
            if not latest_diagnostics_keys:
                latest_diagnostics_keys = [str(key).strip() for key in latest_diagnostics.keys() if str(key).strip()]
            if not latest_artifact_integrity_kind:
                latest_artifact_integrity = latest_diagnostics.get("artifact_integrity") if isinstance(latest_diagnostics.get("artifact_integrity"), dict) else {}
                latest_artifact_integrity_kind = str(latest_artifact_integrity.get("kind") or "").strip()
    diagnostics = inspection.get("diagnostics") if isinstance(inspection.get("diagnostics"), dict) else {}
    artifact_integrity = diagnostics.get("artifact_integrity") if isinstance(diagnostics.get("artifact_integrity"), dict) else {}
    latest_artifact_integrity_kind = str(artifact_integrity.get("kind") or "").strip() or latest_artifact_integrity_kind
    chapter6_hints = dict(inspection.get("chapter6_hints") or {}) if isinstance(inspection.get("chapter6_hints"), dict) else {}
    if not chapter6_hints and isinstance(pipeline_summary.get("chapter6_hints"), dict):
        chapter6_hints = dict(pipeline_summary.get("chapter6_hints") or {})
    return SimpleNamespace(
        resolved_task_id=resolved_task_id,
        resolved_run_id=resolved_run_id,
        latest_rel=latest_rel,
        out_dir_rel=out_dir_rel,
        active_task=active_task,
        agent_review=agent_review,
        pipeline_summary=pipeline_summary,
        recent_failure_summary=recent_failure_summary,
        latest_reason=latest_reason,
        latest_run_type=latest_run_type,
        latest_reuse_mode=latest_reuse_mode,
        latest_diagnostics_keys=latest_diagnostics_keys,
        latest_artifact_integrity_kind=latest_artifact_integrity_kind,
        chapter6_hints=chapter6_hints,
    )


def _choose_resume_recommendation(m, repo_root, latest, inspection, data):
    inspection_candidate_commands = inspection.get("candidate_commands") if isinstance(inspection.get("candidate_commands"), dict) else {}
    candidate_commands = dict(inspection_candidate_commands) if inspection_candidate_commands else m._candidate_commands(data.resolved_task_id, latest or data.latest_rel)
    summary_candidate_commands = (
        data.pipeline_summary.get("candidate_commands")
        if isinstance(data.pipeline_summary.get("candidate_commands"), dict)
        else {}
    )
    for key, value in summary_candidate_commands.items():
        key_text = str(key or "").strip()
        value_text = str(value or "").strip()
        if key_text and value_text:
            candidate_commands[key_text] = value_text

    recommended_action, recommendation_source, recommendation_reason, blocking_signals = _pick_resume_action(
        m, inspection, data.pipeline_summary, data.agent_review, data.active_task, data.resolved_task_id, data.recent_failure_summary
    )
    plans = m._find_related_docs(repo_root, "execution-plans", task_id=data.resolved_task_id, run_id=data.resolved_run_id, latest_rel=data.latest_rel)
    logs = m._find_related_docs(repo_root, "decision-logs", task_id=data.resolved_task_id, run_id=data.resolved_run_id, latest_rel=data.latest_rel)
    active_task_snapshot = m._normalized_active_task_snapshot(data.active_task, inspection_latest=data.latest_rel)
    bottleneck_fields = m._extract_bottleneck_fields(inspection)
    if not bottleneck_fields:
        bottleneck_fields = m._extract_bottleneck_fields(data.pipeline_summary)

    approval = inspection.get("approval") if isinstance(inspection.get("approval"), dict) else {}
    recommended_command = str(inspection.get("recommended_command") or "").strip() or str(data.pipeline_summary.get("recommended_command") or "").strip() or m._recommended_command(
        recommended_action,
        candidate_commands,
        data.chapter6_hints,
        approval,
    )
    forbidden_commands = [str(item).strip() for item in list(inspection.get("forbidden_commands") or []) if str(item).strip()]
    if not forbidden_commands:
        forbidden_commands = [str(item).strip() for item in list(data.pipeline_summary.get("forbidden_commands") or []) if str(item).strip()]
    if not forbidden_commands:
        forbidden_commands = m._forbidden_commands(
            recommended_action=recommended_action,
            commands=candidate_commands,
            chapter6_hints=data.chapter6_hints,
            approval=approval,
        )
    return SimpleNamespace(
        candidate_commands=candidate_commands,
        recommended_action=recommended_action,
        recommendation_reason=recommendation_reason,
        blocking_signals=blocking_signals,
        recommendation_source=recommendation_source,
        plans=plans,
        logs=logs,
        active_task_snapshot=active_task_snapshot,
        bottleneck_fields=bottleneck_fields,
        approval=approval,
        recommended_command=recommended_command,
        forbidden_commands=forbidden_commands,
    )


def _pick_resume_action(m, inspection, pipeline_summary, agent_review, active_task,
                        resolved_task_id, recent_failure_summary):
    inspection_signal = m._recommendation_from_inspection(inspection)
    if inspection_signal is not None:
        recommended_action, recommendation_reason, blocking_signals = inspection_signal
        recommendation_source = "inspection"
    else:
        summary_signal = m._recommendation_from_pipeline_summary(pipeline_summary)
        if summary_signal is not None:
            recommended_action, recommendation_reason, blocking_signals = summary_signal
            recommendation_source = "pipeline-summary"
        else:
            agent_review_signal = m._recommendation_from_agent_review(agent_review)
            if agent_review_signal is not None:
                recommended_action, recommendation_reason, blocking_signals = agent_review_signal
                recommendation_source = "agent-review"
            else:
                active_task_signal = m._recommendation_from_active_task(active_task)
                if active_task_signal is not None:
                    recommended_action, recommendation_reason, blocking_signals = active_task_signal
                    recommendation_source = "active-task"
                else:
                    recommended_action, recommendation_source, recommendation_reason, blocking_signals = m._fallback_recommendation(inspection, resolved_task_id)
    if bool(recent_failure_summary.get("stop_full_rerun_recommended")):
        family = str(recent_failure_summary.get("latest_failure_family") or "").strip()
        same_family_count = int(recent_failure_summary.get("same_family_count") or 0)
        blocking_signals = list(blocking_signals) + [
            f"recent_failure.same_family_count={same_family_count}",
            f"recent_failure.stop_full_rerun_recommended={str(bool(recent_failure_summary.get('stop_full_rerun_recommended'))).lower()}",
        ]
        if family:
            blocking_signals.append(f"recent_failure.family={family}")
    return recommended_action, recommendation_source, recommendation_reason, blocking_signals



def _render_resume_payload(inspection, inspection_rc, data, choices):
    return {
        "task_id": data.resolved_task_id,
        "run_id": data.resolved_run_id,
        "recommended_action": choices.recommended_action,
        "recommended_action_why": choices.recommendation_reason,
        "decision_basis": choices.recommendation_source,
        "blocking_signals": choices.blocking_signals,
        "recommendation_source": choices.recommendation_source,
        "recommendation_reason": choices.recommendation_reason,
        "candidate_commands": choices.candidate_commands,

        "recommended_command": choices.recommended_command,
        "forbidden_commands": choices.forbidden_commands,

        "inspection_exit_code": inspection_rc,
        "inspection": inspection,
        "approval": choices.approval,
        "recent_failure_summary": data.recent_failure_summary,
        "latest_summary_signals": {
            "reason": data.latest_reason,
            "run_type": data.latest_run_type,
            "reuse_mode": data.latest_reuse_mode,
            "artifact_integrity_kind": data.latest_artifact_integrity_kind,
            "diagnostics_keys": data.latest_diagnostics_keys,
        },
        "chapter6_hints": data.chapter6_hints,
        "related_execution_plans": choices.plans,
        "latest_execution_plan": choices.plans[0] if choices.plans else "",
        "related_decision_logs": choices.logs,
        "latest_decision_log": choices.logs[0] if choices.logs else "",
        "agent_review": {
            "path": str(data.agent_review.get("_path") or ""),
            "review_verdict": str(data.agent_review.get("review_verdict") or "").strip(),
            "recommended_action": str(((data.agent_review.get("explain") or {}).get("recommended_action") or data.agent_review.get("recommended_action") or "")).strip(),
            "summary": str(((data.agent_review.get("explain") or {}).get("summary") or "")).strip(),
        },
        "active_task": choices.active_task_snapshot,
        **choices.bottleneck_fields,
    }


def build_resume_payload(
    m,
    *,
    repo_root: Path,
    task_id: str,
    latest: str,
    run_id: str,
    recommendation_only: bool,
) -> tuple[int, dict[str, Any]]:
    active_task = m._load_active_task(repo_root, task_id)
    inspection_rc, inspection, recovered_from_durable, early_payload = _inspect_resume_inputs(
        m, repo_root, task_id, latest, run_id, recommendation_only, active_task
    )
    if early_payload is not None:
        return inspection_rc, early_payload
    data = _read_resume_signals(m, repo_root, task_id, run_id, inspection)
    choices = _choose_resume_recommendation(m, repo_root, latest, inspection, data)
    payload = _render_resume_payload(inspection, inspection_rc, data, choices)
    inspection_rc = _recovery._apply_resume_policy(
        m, repo_root, data.resolved_task_id, data.out_dir_rel, recommendation_only,
        recovered_from_durable, inspection_rc, payload, choices.candidate_commands,
    )
    return inspection_rc, payload
