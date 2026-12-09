"""Resolve durable inspection and recovery recommendations."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _fallback_recommendation(m, inspection: dict[str, Any], task_id: str) -> tuple[str, str, str, list[str]]:
    failure = inspection.get("failure") or {}
    failure_code = str(failure.get("code") or "").strip().lower()
    failed_step = str(inspection.get("failed_step") or "").strip()
    repair_status = str(inspection.get("repair_status") or "").strip().lower()
    signals = [f"failure.code={failure_code or 'unknown'}"]
    if failed_step:
        signals.append(f"failed_step={failed_step}")
    if repair_status:
        signals.append(f"repair_status={repair_status}")
    if failure_code == "ok":
        return (
            "none",
            "inspection",
            "Inspection reported status=ok, so no follow-up action is required before continuing local work.",
            signals,
        )
    if failure_code in {"schema-invalid", "stale-latest", "artifact-missing", "artifact-incomplete"}:
        return (
            "rerun",
            "inspection",
            str(failure.get("message") or "Recovery artifacts are unreliable, so rerun the task pipeline from a clean producer run.").strip(),
            signals,
        )
    if failure_code in {"step-failed", "review-needs-fix"} and task_id:
        step_text = failed_step or "the first failing stage"
        return (
            "resume",
            "inspection",
            f"Inspection shows that {step_text} is the current blocking point, so resume is the lowest-cost recovery path after fixing that issue.",
            signals,
        )
    if failure_code == "aborted":
        return (
            "rerun",
            "inspection",
            "The latest task run was intentionally aborted, so restart from a fresh run instead of resuming the frozen artifact set.",
            signals,
        )
    return (
        "inspect",
        "inspection",
        str(failure.get("message") or "Inspect the latest artifacts before choosing resume or fork.").strip(),
        signals,
    )


def _recommendation_from_agent_review(m, agent_review: dict[str, Any]) -> tuple[str, str, list[str]] | None:
    explain = agent_review.get("explain") if isinstance(agent_review.get("explain"), dict) else {}
    recommended_action = str(explain.get("recommended_action") or agent_review.get("recommended_action") or "").strip().lower()
    if not recommended_action:
        return None
    summary = str(explain.get("summary") or "").strip()
    signals = [f"agent_review.recommended_action={recommended_action}"]
    review_verdict = str(agent_review.get("review_verdict") or "").strip().lower()
    if review_verdict:
        signals.append(f"agent_review.review_verdict={review_verdict}")
    reasons = [str(item).strip() for item in (explain.get("reasons") or []) if str(item).strip()]
    for item in reasons:
        signals.append(f"agent_review.reason={item}")
    return recommended_action, (summary or "Agent review supplied the recovery recommendation."), signals


def _recommendation_from_active_task(m, active_task: dict[str, Any]) -> tuple[str, str, list[str]] | None:
    recommended_action = str(active_task.get("recommended_action") or "").strip().lower()
    if not recommended_action or recommended_action in {"continue", "none"}:
        return None
    why = str(active_task.get("recommended_action_why") or "").strip()
    clean_state = active_task.get("clean_state") if isinstance(active_task.get("clean_state"), dict) else {}
    signals = [f"active_task.recommended_action={recommended_action}"]
    state = str(clean_state.get("state") or "").strip()
    if state:
        signals.append(f"active_task.clean_state={state}")
    llm_status = str(clean_state.get("llm_status") or "").strip()
    if llm_status:
        signals.append(f"active_task.llm_status={llm_status}")
    for agent in clean_state.get("needs_fix_agents") or []:
        signals.append(f"active_task.needs_fix_agent={agent}")
    for agent in clean_state.get("unknown_agents") or []:
        signals.append(f"active_task.unknown_agent={agent}")
    return recommended_action, (why or "Active task sidecar supplied the recovery recommendation."), signals


def _load_pipeline_summary_from_inspection(m, repo_root: Path, inspection: dict[str, Any]) -> dict[str, Any]:
    paths = inspection.get("paths") if isinstance(inspection.get("paths"), dict) else {}
    summary_rel = str(paths.get("summary") or "").strip()
    if not summary_rel:
        return {}
    try:
        return m._read_json(m._resolve_path(repo_root, summary_rel))
    except Exception:
        return {}


def _recommendation_from_pipeline_summary(m, summary_payload: dict[str, Any]) -> tuple[str, str, list[str]] | None:
    recommended_action = str(summary_payload.get("recommended_action") or "").strip().lower()
    if not recommended_action or recommended_action in {"continue", "none"}:
        return None
    why = str(summary_payload.get("recommended_action_why") or "").strip()
    signals = [f"pipeline_summary.recommended_action={recommended_action}"]
    latest_summary_signals = (
        summary_payload.get("latest_summary_signals")
        if isinstance(summary_payload.get("latest_summary_signals"), dict)
        else {}
    )
    reason = str(latest_summary_signals.get("reason") or "").strip()
    if reason:
        signals.append(f"pipeline_summary.latest_reason={reason}")
    chapter6_hints = summary_payload.get("chapter6_hints") if isinstance(summary_payload.get("chapter6_hints"), dict) else {}
    blocked_by = str(chapter6_hints.get("blocked_by") or "").strip()
    if blocked_by:
        signals.append(f"pipeline_summary.blocked_by={blocked_by}")
    return recommended_action, (why or "Pipeline summary supplied the recovery recommendation."), signals


def _recommendation_from_inspection(m, inspection: dict[str, Any]) -> tuple[str, str, list[str]] | None:
    recommended_action = str(inspection.get("recommended_action") or "").strip().lower()
    if not recommended_action or recommended_action in {"continue", "none"}:
        return None
    why = str(inspection.get("recommended_action_why") or "").strip()
    signals = [f"inspection.recommended_action={recommended_action}"]
    latest_summary_signals = inspection.get("latest_summary_signals") if isinstance(inspection.get("latest_summary_signals"), dict) else {}
    reason = str(latest_summary_signals.get("reason") or "").strip()
    if reason:
        signals.append(f"inspection.latest_reason={reason}")
    chapter6_hints = inspection.get("chapter6_hints") if isinstance(inspection.get("chapter6_hints"), dict) else {}
    blocked_by = str(chapter6_hints.get("blocked_by") or "").strip()
    if blocked_by:
        signals.append(f"inspection.blocked_by={blocked_by}")
    return recommended_action, (why or "Inspection payload supplied the recovery recommendation."), signals


def _candidate_commands(m, task_id: str, latest: str) -> dict[str, str]:
    return m._shared_candidate_commands(task_id, latest)


def _recommended_command(
    m,
    recommended_action: str,
    commands: dict[str, str],
    chapter6_hints: dict[str, Any],
    approval: dict[str, Any] | None,
) -> str:
    return m._shared_recommended_command(recommended_action, commands, chapter6_hints, approval)


def _forbidden_commands(
    m,
    *,
    recommended_action: str,
    commands: dict[str, str],
    chapter6_hints: dict[str, Any],
    approval: dict[str, Any] | None,
) -> list[str]:
    return m._shared_forbidden_commands(
        recommended_action=recommended_action,
        commands=commands,
        chapter6_hints=chapter6_hints,
        approval=approval,
    )


def _durable_fallback_inspection(
    m,
    repo_root: Path,
    task_id: str,
    durable_signals: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    latest_dir_rel = str(durable_signals.get("latest_durable_run_dir") or "").strip()
    run_dir = m._resolve_path(repo_root, latest_dir_rel) if latest_dir_rel else None
    summary = m._read_json(run_dir / "summary.json") if (run_dir and (run_dir / "summary.json").is_file()) else {}
    ctx = m._read_json(run_dir / "execution-context.json") if (run_dir and (run_dir / "execution-context.json").is_file()) else {}
    marathon = m._read_json(run_dir / "marathon-state.json") if (run_dir and (run_dir / "marathon-state.json").is_file()) else {}
    run_id = str(summary.get("run_id") or ctx.get("run_id") or marathon.get("run_id") or durable_signals.get("latest_durable_run_id") or "").strip()
    status = str(summary.get("status") or marathon.get("status") or "fail").strip().lower()
    reason = str(summary.get("reason") or marathon.get("stop_reason") or durable_signals.get("blocking_reason") or "").strip()
    failed_step = str(summary.get("failed_step") or ctx.get("failed_step") or "").strip()
    blocked_by = str(durable_signals.get("blocked_by") or "").strip()
    failure_code = "ok" if status == "ok" and not blocked_by else ("step-failed" if failed_step else "artifact-missing")
    hints = {
        "next_action": "inspect" if blocked_by else ("continue" if failure_code == "ok" else "rerun"),
        "can_skip_6_7": False,
        "can_go_to_6_8": False,
        "blocked_by": blocked_by,
        "rerun_forbidden": bool(blocked_by),
        "rerun_override_flag": "",
    }
    inspection = {
        "kind": "pipeline",
        "status": "ok" if failure_code == "ok" else "fail",
        "task_id": task_id,
        "run_id": run_id,
        "failed_step": failed_step,
        "failure": {
            "code": failure_code,
            "message": f"Recovered durable run directory after latest.json removal: {latest_dir_rel}",
            "severity": "none" if failure_code == "ok" else "hard",
        },
        "latest_summary_signals": {
            "reason": reason,
            "run_type": str(summary.get("run_type") or "").strip(),
            "reuse_mode": str(summary.get("reuse_mode") or "none").strip(),
            "artifact_integrity_kind": "",
            "diagnostics_keys": sorted(str(k) for k in (summary.get("diagnostics") or {}).keys()) if isinstance(summary.get("diagnostics"), dict) else [],
        },
        "chapter6_hints": hints,
        "paths": {
            "latest": "",
            "out_dir": latest_dir_rel,
            "summary": f"{latest_dir_rel}/summary.json" if (run_dir and (run_dir / "summary.json").is_file()) else "",
            "execution_context": f"{latest_dir_rel}/execution-context.json" if (run_dir and (run_dir / "execution-context.json").is_file()) else "",
        },
    }
    return (0 if failure_code == "ok" else 1), inspection
