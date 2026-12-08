"""Resolve quantified gates and orchestration phases."""

from __future__ import annotations

from typing import Any


def _route_lane(m, route_payload: dict[str, Any] | None) -> str:
    return str((route_payload or {}).get("preferred_lane") or "").strip().lower() or "inspect-first"


def _route_run_id(m, route_payload: dict[str, Any] | None) -> str:
    return str((route_payload or {}).get("run_id") or "").strip().lower()


def _route_latest_reason(m, route_payload: dict[str, Any] | None) -> str:
    return str((route_payload or {}).get("latest_reason") or "").strip().lower()


def _route_blocked_by(m, route_payload: dict[str, Any] | None) -> str:
    return str((route_payload or {}).get("blocked_by") or "").strip().lower()


def _route_execution_allowed(m, route_payload: dict[str, Any] | None) -> bool:
    return bool(m.route_execution_policy(route_payload).get("execution_allowed"))


def _route_next_action(m, route_payload: dict[str, Any] | None) -> str:
    route = route_payload or {}
    value = route.get("chapter6_next_action")
    if value is None:
        value = route.get("next_action")
    if value is None:
        hints = route.get("chapter6_hints") if isinstance(route.get("chapter6_hints"), dict) else {}
        value = hints.get("next_action") if isinstance(hints, dict) else ""
    return m._normalize_action(value)


def _route_run_type(m, route_payload: dict[str, Any] | None) -> str:
    return str((route_payload or {}).get("latest_run_type") or (route_payload or {}).get("run_type") or "").strip().lower()


def _route_forbidden_commands(m, route_payload: dict[str, Any] | None) -> list[str]:
    route = route_payload or {}
    raw_value = route.get("forbidden_commands")
    if raw_value is None:
        return []
    if isinstance(raw_value, str):
        items = [segment.strip() for segment in raw_value.split("|")]
        return [item for item in items if item and item.lower() != "none"]
    if isinstance(raw_value, (list, tuple, set)):
        return [str(item).strip() for item in raw_value if str(item).strip()]
    value = str(raw_value).strip()
    return [value] if value else []


def _initial_route_has_recovery_signal(m, route_payload: dict[str, Any] | None) -> bool:
    route = route_payload or {}
    return bool(
        m._route_run_id(route) not in {"", "n/a"}
        or m._route_latest_reason(route) not in {"", "n/a", "none"}
        or m._route_blocked_by(route) not in {"", "n/a", "none"}
        or m._route_next_action(route) not in {"", "n/a", "none"}
        or bool(m._route_forbidden_commands(route))
    )


def _evaluate_route_state(m, route_payload: dict[str, Any] | None, *, allow_needs_fix: bool) -> dict[str, Any]:
    blocked_by = m._route_blocked_by(route_payload)
    latest_reason = m._route_latest_reason(route_payload)
    latest_run_type = m._route_run_type(route_payload)
    lane = m._route_lane(route_payload)
    next_action = m._route_next_action(route_payload)
    has_recovery_signal = m._initial_route_has_recovery_signal(route_payload)
    execution_allowed = m._route_execution_allowed(route_payload)
    stop_reason = ""
    needs_fix = False

    if not execution_allowed or blocked_by in {"chapter5_readiness", "b_route_chapter6_gate", "b_route_chapter6_recovery", "b_route_defect_routing"} or lane in {"blocked-by-b-route-gate", "return-to-owning-stage"}:
        stop_reason = blocked_by or "b_route_chapter6_gate"
    elif has_recovery_signal:
        if blocked_by == "artifact_integrity" or latest_reason == "planned_only_incomplete" or latest_run_type == "planned-only":
            stop_reason = "artifact-integrity"
        elif blocked_by in {"approval_pending", "approval_invalid"}:
            stop_reason = blocked_by
        elif blocked_by == "approval_approved" and next_action not in {"fork", "continue", ""}:
            stop_reason = blocked_by
        elif next_action == "fix-and-resume":
            stop_reason = "fix-deterministic"
        elif next_action in {
            "pause",
            "fork",
            "resume",
            "inspect",
            "rerun",
            "inspect-first",
            "record-residual",
            "repo-noise-stop",
            "fix-deterministic",
            "run-6.7",
        }:
            stop_reason = next_action
        elif lane in {"repo-noise-stop", "fix-deterministic", "inspect-first", "record-residual", "run-6.7"}:
            stop_reason = lane
        elif blocked_by in {"rerun_guard", "llm_retry_stop_loss", "sc_test_retry_stop_loss", "waste_signals", "repo-noise", "recent_failure_summary"}:
            stop_reason = blocked_by

    if allow_needs_fix and execution_allowed and stop_reason != "chapter5_readiness":
        if next_action in {"run-6.8", "needs-fix-fast"}:
            needs_fix = True
        elif next_action not in {"continue", "pause", "fork", "resume", "inspect", "rerun", "fix-and-resume"}:
            needs_fix = lane == "run-6.8"

    return {
        "has_recovery_signal": has_recovery_signal,
        "execution_allowed": execution_allowed,
        "lane": lane,
        "next_action": next_action,
        "blocked_by": blocked_by,
        "latest_reason": latest_reason,
        "latest_run_type": latest_run_type,
        "stop_reason": stop_reason,
        "needs_fix": needs_fix,
    }


def _route_stop_reason(m, route_payload: dict[str, Any] | None) -> str:
    return str(m._evaluate_route_state(route_payload, allow_needs_fix=False)["stop_reason"] or "")


def _route_is_blocking(m, route_payload: dict[str, Any] | None) -> bool:
    return bool(m._route_stop_reason(route_payload))


def _route_requires_needs_fix(m, route_payload: dict[str, Any] | None) -> bool:
    return bool(m._evaluate_route_state(route_payload, allow_needs_fix=True)["needs_fix"])


def _stringify_cmd(m, cmd: list[str]) -> str:
    return " ".join(str(item).strip() for item in list(cmd) if str(item).strip())


def _command_is_forbidden(m, route_payload: dict[str, Any] | None, cmd: list[str]) -> bool:
    cmd_text = m._stringify_cmd(cmd)
    forbidden = m._route_forbidden_commands(route_payload)
    return bool(cmd_text and cmd_text in forbidden)


def _normalize_action(m, value: Any) -> str:
    return str(value or "").strip().lower().replace("_", "-")


def _approval_stop_reason(m, resume_payload: dict[str, Any] | None, *, desired_action: str) -> str:
    payload = resume_payload if isinstance(resume_payload, dict) else {}
    approval = payload.get("approval") if isinstance(payload.get("approval"), dict) else {}
    required_action = m._normalize_action(approval.get("required_action"))
    if required_action != "fork":
        return ""
    status = m._normalize_action(approval.get("status"))
    allowed_actions = {
        m._normalize_action(item)
        for item in list(approval.get("allowed_actions") or [])
        if m._normalize_action(item)
    }
    desired = m._normalize_action(desired_action) or "resume"
    if desired == "needs-fix-fast":
        desired = "resume"
    if status == "pending":
        return "approval_pending"
    if status == "approved":
        if desired == "resume" and "fork" not in allowed_actions:
            return ""
        if desired == "fork" or "fork" in allowed_actions:
            return ""
        return "approval_approved"
    if status in {"invalid", "mismatched"}:
        return "approval_invalid"
    if status == "denied" and allowed_actions and desired not in allowed_actions:
        return "approval_denied"
    return ""


def _no_increment_stop_reason(m, resume_payload: dict[str, Any] | None, route_payload: dict[str, Any] | None) -> str:
    payload = resume_payload if isinstance(resume_payload, dict) else {}
    run_event_summary = payload.get("run_event_summary") if isinstance(payload.get("run_event_summary"), dict) else {}
    turn_count = int(run_event_summary.get("turn_count") or 0)
    if turn_count < 2:
        return ""
    if list(run_event_summary.get("new_reviewers") or []):
        return ""
    if list(run_event_summary.get("new_sidecars") or []):
        return ""
    if bool(run_event_summary.get("approval_changed")):
        return ""
    recommended_action = m._normalize_action(payload.get("recommended_action"))
    latest_reason = m._route_latest_reason(route_payload)
    preferred_lane = m._route_lane(route_payload)
    reviewer_only_lane = recommended_action == "needs-fix-fast" or m._route_requires_needs_fix(route_payload)
    reviewer_only_reason = latest_reason.startswith("rerun_blocked:repeat_review_needs_fix") or latest_reason.startswith(
        "rerun_blocked:deterministic_green_llm_not_clean"
    )
    if reviewer_only_lane or reviewer_only_reason or preferred_lane == "run-6.8":
        return "record-residual"
    return ""


def _decide_phase(
    m,
    route_payload: dict[str, Any] | None,
    *,
    allow_needs_fix: bool,
    resume_payload: dict[str, Any] | None,
) -> dict[str, str]:
    payload = resume_payload if isinstance(resume_payload, dict) else {}
    approval = payload.get("approval") if isinstance(payload.get("approval"), dict) else {}
    required_action = m._normalize_action(approval.get("required_action"))
    status = m._normalize_action(approval.get("status"))
    allowed_actions = {
        m._normalize_action(item)
        for item in list(approval.get("allowed_actions") or [])
        if m._normalize_action(item)
    }
    route_eval = m._evaluate_route_state(route_payload, allow_needs_fix=allow_needs_fix)
    next_action = str(route_eval["next_action"] or "")
    blocked_by = str(route_eval["blocked_by"] or "")
    approval_resume_stop_reason = m._approval_stop_reason(resume_payload, desired_action="resume")
    approval_fork_ready = required_action == "fork" and status == "approved" and ("fork" in allowed_actions or not allowed_actions)
    no_increment_stop_reason = m._no_increment_stop_reason(resume_payload, route_payload)

    if not bool(route_eval["execution_allowed"]) or blocked_by in {"chapter5_readiness", "b_route_chapter6_gate", "b_route_chapter6_recovery", "b_route_defect_routing"}:
        return {
            "action": "blocked",
            "stop_reason": blocked_by if blocked_by in {"b_route_chapter6_gate", "b_route_chapter6_recovery", "b_route_defect_routing"} else "chapter5_readiness",
        }
    if approval_resume_stop_reason:
        return {
            "action": "blocked",
            "stop_reason": approval_resume_stop_reason,
        }
    if approval_fork_ready and (next_action in {"", "fork"} or blocked_by == "approval_approved"):
        return {
            "action": "fork",
            "stop_reason": "fork",
        }
    if no_increment_stop_reason:
        return {
            "action": "blocked",
            "stop_reason": no_increment_stop_reason,
        }
    if next_action == "continue":
        return {
            "action": "complete",
            "stop_reason": "continue",
        }
    if bool(route_eval["needs_fix"]):
        return {
            "action": "needs-fix-fast",
            "stop_reason": "",
        }

    stop_reason = str(route_eval["stop_reason"] or "")
    if stop_reason == "fork" and approval_fork_ready:
        return {
            "action": "fork",
            "stop_reason": "fork",
        }
    if stop_reason:
        return {
            "action": "blocked",
            "stop_reason": stop_reason,
        }
    return {
        "action": "continue",
        "stop_reason": "",
    }


def build_orchestration_decision(
    m,
    *,
    initial_route: dict[str, Any],
    post_review_route: dict[str, Any],
    final_route: dict[str, Any],
    resume_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    initial_route_eval = m._evaluate_route_state(initial_route, allow_needs_fix=True)
    post_review_route_eval = m._evaluate_route_state(post_review_route, allow_needs_fix=True)
    final_route_eval = m._evaluate_route_state(final_route, allow_needs_fix=True)
    initial_phase = m._decide_phase(initial_route, allow_needs_fix=True, resume_payload=resume_payload)
    if initial_phase["action"] == "continue" and not bool(initial_route_eval["has_recovery_signal"]):
        initial_phase = {
            "action": "full-path",
            "stop_reason": "",
        }

    post_review_phase = m._decide_phase(post_review_route, allow_needs_fix=True)
    final_phase = m._decide_phase(final_route, allow_needs_fix=True)
    return {
        "initial_phase": initial_phase,
        "post_review_phase": post_review_phase,
        "final_phase": final_phase,
        "route_evaluations": {
            "initial": initial_route_eval,
            "post_review": post_review_route_eval,
            "final": final_route_eval,
        },
    }
