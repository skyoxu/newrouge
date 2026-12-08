"""Derive Chapter 6 recovery hints and command recommendations."""

from __future__ import annotations

from typing import Any


def _hint(next_action, blocked_by, *, can_skip=False, can_go=False, rerun_forbidden=False, override_flag=""):
    return {
        "next_action": next_action,
        "can_skip_6_7": can_skip,
        "can_go_to_6_8": can_go,
        "blocked_by": blocked_by,
        "rerun_forbidden": rerun_forbidden,
        "rerun_override_flag": override_flag,
    }


def _approval_hints(approval_required_action, approval_status, approval_recommended_action,
                    approval_allowed_actions, approval_blocked_actions):
    if approval_required_action != "fork":
        return None
    next_action = approval_recommended_action or "inspect"
    if next_action in approval_blocked_actions or (approval_allowed_actions and next_action not in approval_allowed_actions):
        return _hint("inspect", "approval_invalid", rerun_forbidden=True)
    if approval_status in {"pending", "approved", "denied"}:
        return _hint(next_action, "approval_" + approval_status, rerun_forbidden=True)
    if approval_status in {"invalid", "mismatched"}:
        return _hint(next_action, "approval_invalid", rerun_forbidden=True)
    return None


def _rerun_guard_hints(reason):
    if reason.startswith((
        "rerun_blocked:chapter6_route_run_6_8",
        "rerun_blocked:deterministic_green_llm_not_clean",
        "rerun_blocked:repeat_review_needs_fix",
    )):
        return _hint("needs-fix-fast", "rerun_guard", can_skip=True, can_go=True,
                     rerun_forbidden=True, override_flag="--allow-full-rerun")
    if reason.startswith("rerun_blocked:chapter6_route_fix_deterministic"):
        return _hint("fix-and-resume", "rerun_guard", rerun_forbidden=True, override_flag="--allow-full-rerun")
    if reason.startswith(("rerun_blocked:chapter6_route_repo_noise_stop", "rerun_blocked:chapter6_route_inspect_first")):
        return _hint("inspect", "rerun_guard", rerun_forbidden=True, override_flag="--allow-full-rerun")
    if reason.startswith("rerun_blocked:repeat_deterministic_failure"):
        return _hint("inspect", "rerun_guard", rerun_forbidden=True,
                     override_flag="--allow-repeat-deterministic-failures")
    if reason.startswith((
        "rerun_blocked:dirty_worktree_unsafe_paths_ceiling",
        "rerun_blocked:dirty_worktree_changed_paths_ceiling",
        "rerun_blocked:profile_drift_change_scope_ceiling",
    )):
        return _hint("inspect", "rerun_guard", rerun_forbidden=True,
                     override_flag="--allow-large-change-scope-rerun")
    return None


def _diagnostic_hints(reason, artifact_integrity_kind, failure_code, diagnostics_keys, recent_failure_summary):
    if "llm_retry_stop_loss" in diagnostics_keys:
        return _hint("needs-fix-fast", "llm_retry_stop_loss", can_skip=True, can_go=True,
                     rerun_forbidden=True, override_flag="--allow-full-rerun")
    if "sc_test_retry_stop_loss" in diagnostics_keys and failure_code == "step-failed":
        return _hint("rerun", "sc_test_retry_stop_loss", rerun_forbidden=True)
    if "waste_signals" in diagnostics_keys and failure_code == "step-failed":
        return _hint("resume", "waste_signals", rerun_forbidden=True)
    if bool(recent_failure_summary.get("stop_full_rerun_recommended")) and failure_code in {"step-failed", "review-needs-fix"}:
        return _hint("inspect", "recent_failure_summary", rerun_forbidden=True)
    if reason == "planned_only_incomplete" or artifact_integrity_kind == "planned_only_incomplete":
        return _hint("rerun", "artifact_integrity")
    if failure_code == "ok":
        return _hint("continue", "", can_skip=True)
    if failure_code == "step-failed":
        return _hint("fix-and-resume", "deterministic_failure")
    if failure_code in {"schema-invalid", "artifact-missing", "stale-latest", "artifact-incomplete"}:
        return _hint("rerun", "artifact_integrity")
    return _hint("inspect", failure_code or "unknown")


def _derive_chapter6_hints(
    m,
    *,
    failure: dict[str, Any],
    latest_summary_signals: dict[str, Any],
    recent_failure_summary: dict[str, Any],
    approval: dict[str, Any],
) -> dict[str, Any]:
    reason = str(latest_summary_signals.get("reason") or "").strip().lower()
    artifact_integrity_kind = str(latest_summary_signals.get("artifact_integrity_kind") or "").strip().lower()
    failure_code = str(failure.get("code") or "").strip().lower()
    approval_required_action = str(approval.get("required_action") or "").strip().lower()
    approval_status = str(approval.get("status") or "").strip().lower()
    approval_recommended_action = str(approval.get("recommended_action") or "").strip().lower()
    approval_allowed_actions = {
        str(item).strip().lower()
        for item in list(approval.get("allowed_actions") or [])
        if str(item).strip()
    }
    approval_blocked_actions = {
        str(item).strip().lower()
        for item in list(approval.get("blocked_actions") or [])
        if str(item).strip()
    }
    diagnostics_keys = {
        str(key).strip().lower()
        for key in (latest_summary_signals.get("diagnostics_keys") or [])
        if str(key).strip()
    }
    decision = _approval_hints(approval_required_action, approval_status, approval_recommended_action,
                               approval_allowed_actions, approval_blocked_actions)
    if decision is not None:
        return decision
    decision = _rerun_guard_hints(reason)
    if decision is not None:
        return decision

    return _diagnostic_hints(reason, artifact_integrity_kind, failure_code, diagnostics_keys, recent_failure_summary)


def _derive_recommended_action_why(
    m,
    *,
    failure: dict[str, Any],
    chapter6_hints: dict[str, Any],
    latest_summary_signals: dict[str, Any],
    approval: dict[str, Any],
) -> str:
    blocked_by = str(chapter6_hints.get("blocked_by") or "").strip().lower()
    next_action = str(chapter6_hints.get("next_action") or "").strip().lower()
    reason = str(latest_summary_signals.get("reason") or "").strip()
    artifact_integrity_kind = str(latest_summary_signals.get("artifact_integrity_kind") or "").strip().lower()
    failure_code = str(failure.get("code") or "").strip().lower()
    failure_message = str(failure.get("message") or "").strip()
    approval_reason = str(approval.get("reason") or "").strip()

    if blocked_by == "approval_pending":
        return approval_reason or "Fork approval is pending; pause recovery until the approval request is approved or denied."
    if blocked_by == "approval_approved":
        return approval_reason or "Fork approval is approved; continue with the fork path instead of resuming the current run."
    if blocked_by == "approval_denied":
        return approval_reason or "Fork approval was denied; continue by resuming the current run instead of forking."
    if blocked_by == "approval_invalid":
        return approval_reason or "Approval sidecars are invalid or mismatched; inspect and repair them before continuing recovery."

    if blocked_by == "rerun_guard":
        if reason.startswith("rerun_blocked:chapter6_route_run_6_8"):
            return "The latest Chapter 6 route already proved deterministic evidence is sufficient; continue with needs-fix-fast instead of reopening a full 6.7."
        if reason.startswith("rerun_blocked:chapter6_route_fix_deterministic"):
            return "The latest Chapter 6 route says a deterministic root cause still blocks progress; fix that first, then resume."
        if reason.startswith("rerun_blocked:chapter6_route_repo_noise_stop"):
            return "The latest Chapter 6 route classified this failure as repo noise or process contention; inspect the artifacts and environment before paying for another rerun."
        if reason.startswith("rerun_blocked:chapter6_route_inspect_first"):
            return "The latest Chapter 6 route requires inspection first; read the current artifacts before choosing 6.7 or 6.8."
        if reason.startswith("rerun_blocked:deterministic_green_llm_not_clean"):
            return "Deterministic evidence is already green; do not pay for another full 6.7. Continue with 6.8 or needs-fix-fast."
        if reason.startswith("rerun_blocked:repeat_review_needs_fix"):
            return "Recent reviewer-only reruns already repeated the same Needs Fix family; continue with needs-fix-fast or record the remaining findings instead of reopening 6.7."
        if reason.startswith("rerun_blocked:repeat_deterministic_failure"):
            return "Recent deterministic failures already repeated with the same fingerprint; inspect and fix the root cause before rerunning 6.7."
        if (
            reason.startswith("rerun_blocked:dirty_worktree_unsafe_paths_ceiling")
            or reason.startswith("rerun_blocked:dirty_worktree_changed_paths_ceiling")
            or reason.startswith("rerun_blocked:profile_drift_change_scope_ceiling")
        ):
            return "Current changes exceed the standard Chapter 6 safe scope; shrink the dirty worktree or inspect/reset the drift before paying for another full 6.7."
        return "A rerun guard is active; check the latest diagnostics before paying for another full rerun."
    if blocked_by == "llm_retry_stop_loss":
        return "This run already stopped after the first costly llm timeout; continue with the narrow llm-only closure path instead of reopening deterministic steps."
    if blocked_by == "sc_test_retry_stop_loss":
        return "The pipeline already proved the unit root cause and stopped the same-run retry; fix the unit issue first, then start a fresh run."
    if blocked_by == "waste_signals":
        return "Unit failure was already known before more expensive engine-lane work continued; fix the unit/root cause before paying that cost again."
    if blocked_by == "recent_failure_summary":
        return "Recent failed runs already repeat the same failure family; inspect the repeated fingerprint and fix the root cause before paying for another full rerun."
    if blocked_by == "artifact_integrity":
        if reason == "planned_only_incomplete" or artifact_integrity_kind == "planned_only_incomplete":
            return "The latest bundle only contains planned-only evidence; rerun 6.7 from a real producer bundle before trusting later Chapter 6 steps."
        return "Latest artifacts are incomplete or stale; rerun from a real producer bundle before trusting the recovery path."
    if failure_code == "ok":
        return "Inspection is green; continue local work without reopening the full review pipeline."
    if next_action == "fix-and-resume":
        return "Deterministic evidence found a concrete failing step; fix that root cause first, then resume from the existing task lane."
    if next_action == "resume":
        return "Resume is the lowest-cost path after fixing the current blocking issue in the existing artifact set."
    if next_action == "needs-fix-fast":
        return "Deterministic evidence is already sufficient; use the narrow needs-fix-fast closure path instead of paying for another full rerun."
    if next_action == "rerun":
        return failure_message or "Recovery artifacts are not reliable enough to continue, so rerun from a fresh producer bundle."
    return failure_message or "Inspect the latest artifacts before choosing resume or rerun."


def _merge_candidate_commands(m, base: dict[str, str], override: dict[str, Any]) -> dict[str, str]:
    merged = dict(base)
    for key, value in override.items():
        key_text = str(key or "").strip()
        value_text = str(value or "").strip()
        if key_text and value_text:
            merged[key_text] = value_text
    return merged


def _repair_guide_recommendation(m, repair_guide: dict[str, Any]) -> tuple[str, str, str]:
    recommendations = repair_guide.get("recommendations") if isinstance(repair_guide.get("recommendations"), list) else []
    if not recommendations:
        return "", "", ""
    for item in recommendations:
        if not isinstance(item, dict):
            continue
        rec_id = str(item.get("id") or "").strip()
        action = m._REPAIR_GUIDE_ACTION_MAP.get(rec_id, "")
        if not action:
            continue
        commands = [str(cmd).strip() for cmd in list(item.get("commands") or []) if str(cmd).strip()]
        why = str(item.get("why") or "").strip() or str(item.get("title") or "").strip()
        return action, why, (commands[0] if commands else "")
    return "", "", ""


def _local_hard_check_recommendation(
    m,
    *,
    failure: dict[str, Any],
    repair_guide: dict[str, Any],
    candidate_commands: dict[str, str],
) -> tuple[str, str, list[str], str]:
    failure_code = str(failure.get("code") or "").strip().lower()
    if failure_code == "ok":
        inspect_cmd = str(candidate_commands.get("inspect") or "").strip()
        return (
            "inspect",
            "Repo-scoped hard checks are clean. Inspect the latest bundle only when you need to review the recorded evidence.",
            [],
            inspect_cmd,
        )

    failed_step = str(repair_guide.get("failed_step") or "").strip()
    rerun_cmd = str(candidate_commands.get("rerun") or "").strip()
    why = "Repo-scoped hard checks found a concrete failing step; fix that root cause first, then rerun the same entrypoint."
    if failed_step:
        why = f"Repo-scoped hard checks failed at {failed_step}; fix that root cause first, then rerun the same entrypoint."
    return ("rerun", why, [], rerun_cmd)
