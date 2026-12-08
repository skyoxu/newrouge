"""Render Chapter 6 recovery context and commands."""

from __future__ import annotations

from typing import Any
from types import SimpleNamespace


def _markdown_line(key, value):
    return f"- {key}: {value}"


def _render_markdown_header(m, payload, review):
    lines = [
        "# Task Resume Summary",
        "",
        _markdown_line("Task id", f"`{payload.get('task_id')}`" if payload.get("task_id") else "n/a"),
        _markdown_line("Run id", f"`{payload.get('run_id')}`" if payload.get("run_id") else "n/a"),
        _markdown_line("Recommended action", str(payload.get("recommended_action") or "none")),
        _markdown_line("Recommended action why", str(payload.get("recommended_action_why") or "n/a")),
        _markdown_line("Decision basis", str(payload.get("decision_basis") or "inspection")),
        _markdown_line("Recommendation source", str(payload.get("recommendation_source") or "inspection")),
        _markdown_line("Recommendation reason", str(payload.get("recommendation_reason") or "n/a")),
        _markdown_line("Inspection status", str(review.inspection.get("status") or "unknown")),
        _markdown_line("Failure code", str(review.failure.get("code") or "unknown")),
        _markdown_line("Recommended command", f"`{review.recommended_command}`" if review.recommended_command else "n/a"),
        _markdown_line("Forbidden commands", ", ".join(f"`{item}`" for item in review.forbidden_commands) if review.forbidden_commands else "none"),
        _markdown_line("Latest pointer", f"`{review.paths.get('latest')}`" if review.paths.get("latest") else "n/a"),
        _markdown_line("Latest reason", str(review.latest_summary_signals.get("reason") or "n/a")),
        _markdown_line("Latest run type", str(review.latest_summary_signals.get("run_type") or "n/a")),
        _markdown_line("Latest reuse mode", str(review.latest_summary_signals.get("reuse_mode") or "n/a")),
        _markdown_line("Latest artifact integrity", str(review.latest_summary_signals.get("artifact_integrity_kind") or "none")),
        _markdown_line(
            "Latest diagnostics keys",
            ", ".join(f"`{item}`" for item in list(review.latest_summary_signals.get("diagnostics_keys") or []))
            if list(review.latest_summary_signals.get("diagnostics_keys") or [])
            else "none",
        ),
        _markdown_line("Dominant cost phase", str(payload.get("dominant_cost_phase") or "n/a")),
        _markdown_line("Step duration totals", m._format_metric_map(review.step_duration_totals) or "none"),
        _markdown_line("Step duration avg", m._format_metric_map(review.step_duration_avg) or "none"),
        _markdown_line("Round failure kind counts", m._format_metric_map(review.round_failure_kind_counts) or "none"),
        _markdown_line("Chapter6 next action", str(review.chapter6_hints.get("next_action") or "n/a")),
        _markdown_line("Chapter6 can skip 6.7", "yes" if bool(review.chapter6_hints.get("can_skip_6_7")) else "no"),
        _markdown_line("Chapter6 can go to 6.8", "yes" if bool(review.chapter6_hints.get("can_go_to_6_8")) else "no"),
        _markdown_line("Chapter6 blocked by", str(review.chapter6_hints.get("blocked_by") or "n/a")),
        _markdown_line("Chapter6 rerun forbidden", "yes" if bool(review.chapter6_hints.get("rerun_forbidden")) else "no"),
        _markdown_line("Chapter6 rerun override", str(review.chapter6_hints.get("rerun_override_flag") or "n/a")),
        _markdown_line("Chapter6 stop-loss note", review.stop_loss_note or "n/a"),
        _markdown_line("Approval required action", str(review.approval.get("required_action") or "n/a")),
        _markdown_line("Approval status", str(review.approval.get("status") or "n/a")),
        _markdown_line("Approval decision", str(review.approval.get("decision") or "n/a")),
        _markdown_line("Approval recommended action", str(review.approval.get("recommended_action") or "n/a")),
        _markdown_line(
            "Approval allowed actions",
            ", ".join(str(item).strip() for item in list(review.approval.get("allowed_actions") or []) if str(item).strip()) or "none",
        ),
        _markdown_line(
            "Approval blocked actions",
            ", ".join(str(item).strip() for item in list(review.approval.get("blocked_actions") or []) if str(item).strip()) or "none",
        ),
        _markdown_line("Approval reason", str(review.approval.get("reason") or "n/a")),
        _markdown_line(
            "Recent failure family",
            str(review.recent_failure_summary.get("latest_failure_family") or "n/a"),
        ),
        _markdown_line(
            "Recent same-family count",
            str(int(review.recent_failure_summary.get("same_family_count") or 0)) if review.recent_failure_summary else "0",
        ),
        _markdown_line(
            "Recent stop-full-rerun",
            "yes" if bool(review.recent_failure_summary.get("stop_full_rerun_recommended")) else "no",
        ),
        _markdown_line("Pipeline out dir", f"`{review.paths.get('out_dir')}`" if review.paths.get("out_dir") else "n/a"),
        _markdown_line("Latest execution plan", f"`{payload.get('latest_execution_plan')}`" if payload.get("latest_execution_plan") else "none"),
        _markdown_line("Latest decision log", f"`{payload.get('latest_decision_log')}`" if payload.get("latest_decision_log") else "none"),
        _markdown_line("Inspect command", f"`{review.commands.get('inspect')}`" if review.commands.get("inspect") else "n/a"),
        _markdown_line("Resume command", f"`{review.commands.get('resume')}`" if review.commands.get("resume") else "n/a"),
        _markdown_line("Fork command", f"`{review.commands.get('fork')}`" if review.commands.get("fork") else "n/a"),
        _markdown_line("Rerun command", f"`{review.commands.get('rerun')}`" if review.commands.get("rerun") else "n/a"),
        _markdown_line("Needs Fix command", f"`{review.commands.get('needs_fix_fast')}`" if review.commands.get("needs_fix_fast") else "n/a"),
    ]
    return lines


def _add_markdown_task_details(payload, lines):
    agent_review = payload.get("agent_review") or {}
    active_task = payload.get("active_task") or {}
    if agent_review.get("path"):
        lines.extend(
            [
                _markdown_line("Agent review", f"`{agent_review.get('path')}`"),
                _markdown_line("Agent review verdict", str(agent_review.get("review_verdict") or "unknown")),
                _markdown_line("Agent review summary", str(agent_review.get("summary") or "n/a")),
            ]
        )
    if active_task.get("path"):
        lines.extend(
            [
                _markdown_line("Active task summary", f"`{active_task.get('path')}`"),
                _markdown_line("Active task status", str(active_task.get("status") or "unknown")),
                _markdown_line("Active task recommendation", str(active_task.get("recommended_action") or "n/a")),
                _markdown_line("Active task latest pointer", f"`{active_task.get('latest_json')}`" if active_task.get("latest_json") else "n/a"),
            ]
        )
        if bool(active_task.get("latest_json_repaired")) and active_task.get("reported_latest_json"):
            lines.append(
                _markdown_line(
                    "Active task latest pointer repaired from",
                    f"`{active_task.get('reported_latest_json')}`",
                )
            )
        if bool(active_task.get("latest_json_mismatch")) and active_task.get("reported_latest_json"):
            lines.append(
                _markdown_line(
                    "Active task reported latest pointer",
                    f"`{active_task.get('reported_latest_json')}`",
                )
            )


def _render_markdown(m, payload: dict[str, Any]) -> str:
    inspection = payload.get("inspection") or {}
    failure = inspection.get("failure") or {}
    paths = inspection.get("paths") or {}
    commands = payload.get("candidate_commands") or {}
    latest_summary_signals = payload.get("latest_summary_signals") if isinstance(payload.get("latest_summary_signals"), dict) else {}
    chapter6_hints = payload.get("chapter6_hints") if isinstance(payload.get("chapter6_hints"), dict) else {}
    step_duration_totals = payload.get("step_duration_totals") if isinstance(payload.get("step_duration_totals"), dict) else {}
    step_duration_avg = payload.get("step_duration_avg") if isinstance(payload.get("step_duration_avg"), dict) else {}
    round_failure_kind_counts = payload.get("round_failure_kind_counts") if isinstance(payload.get("round_failure_kind_counts"), dict) else {}

    approval = payload.get("approval") if isinstance(payload.get("approval"), dict) else {}

    recommended_command = str(payload.get("recommended_command") or "").strip() or m._recommended_command(
        str(payload.get("recommended_action") or ""),
        commands,
        chapter6_hints,

        approval,

    )
    forbidden_commands = [str(item).strip() for item in list(payload.get("forbidden_commands") or []) if str(item).strip()]
    if not forbidden_commands:
        forbidden_commands = m._forbidden_commands(
            recommended_action=str(payload.get("recommended_action") or ""),
            commands=commands,
            chapter6_hints=chapter6_hints,

            approval=approval,

        )
    recent_failure_summary = payload.get("recent_failure_summary") if isinstance(payload.get("recent_failure_summary"), dict) else {}
    stop_loss_note = m._chapter6_stop_loss_note(chapter6_hints, latest_summary_signals)
    review = SimpleNamespace(
        inspection=inspection,
        failure=failure,
        paths=paths,
        commands=commands,
        latest_summary_signals=latest_summary_signals,
        chapter6_hints=chapter6_hints,
        step_duration_totals=step_duration_totals,
        step_duration_avg=step_duration_avg,
        round_failure_kind_counts=round_failure_kind_counts,
        approval=approval,
        recommended_command=recommended_command,
        forbidden_commands=forbidden_commands,
        recent_failure_summary=recent_failure_summary,
        stop_loss_note=stop_loss_note,
    )
    lines = _render_markdown_header(m, payload, review)
    _add_markdown_task_details(payload, lines)
    related_plans = payload.get("related_execution_plans") or []
    related_logs = payload.get("related_decision_logs") or []
    blocking_signals = payload.get("blocking_signals") or []
    lines.append(_markdown_line("Blocking signals", ", ".join(f"`{item}`" for item in blocking_signals) if blocking_signals else "none"))
    lines.append(_markdown_line("Related execution plans", ", ".join(f"`{item}`" for item in related_plans) if related_plans else "none"))
    lines.append(_markdown_line("Related decision logs", ", ".join(f"`{item}`" for item in related_logs) if related_logs else "none"))
    lines.append("")
    return "\n".join(lines)


def _render_recommendation_only(m, payload: dict[str, Any]) -> str:
    fields = m._compact_recommendation_payload(payload)
    return "\n".join(f"{key}={value}" for key, value in fields.items()) + "\n"


def _compact_recommendation_payload(m, payload: dict[str, Any]) -> dict[str, str]:
    return m.compact_recommendation_fields(payload)
