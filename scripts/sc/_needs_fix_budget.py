#!/usr/bin/env python3
"""Budget, timeout overrides, and delivery-profile helpers for sc-needs-fix-fast."""

from __future__ import annotations

import argparse
from functools import wraps
from pathlib import Path
from typing import Any


def _bind(fn: Any, nf: Any) -> Any:
    @wraps(fn)
    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        return fn(*args, nf=nf, **kwargs)

    return _wrapped


def elapsed_sec(start_monotonic: float, *, nf: Any) -> int:
    return int(max(0.0, nf.time.monotonic() - start_monotonic))


def remain_sec(start_monotonic: float, budget_min: int, *, nf: Any) -> int:
    return int(max(0.0, budget_min * 60 - nf.elapsed_sec(start_monotonic)))


def cap_targeted_single_agent_timeouts(
    *,
    run_agents: list[str],
    current_source: str,
    llm_timeout_sec: int,
    agent_timeout_sec: int,
    explicit_llm_timeout: bool,
    explicit_agent_timeout: bool,
    final_pass: bool,
) -> tuple[int, int]:
    targeted_sources = {
        "agent-review-targeted",
        "previous-llm-summary-precise",
        "change-scope-targeted",
    }
    if final_pass or len(list(run_agents)) != 1 or str(current_source or "").strip() not in targeted_sources:
        return int(llm_timeout_sec), int(agent_timeout_sec)

    next_llm_timeout = int(llm_timeout_sec)
    next_agent_timeout = int(agent_timeout_sec)
    if not explicit_llm_timeout:
        next_llm_timeout = min(next_llm_timeout, 480)
    if not explicit_agent_timeout:
        next_agent_timeout = min(next_agent_timeout, 180)
    next_agent_timeout = min(next_agent_timeout, next_llm_timeout)
    return max(120, next_llm_timeout), max(60, next_agent_timeout)


def _resolve_small_diff_timeout_scope(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    nf: Any,
) -> tuple[dict[str, Any], dict[str, Any], bool, dict[str, Any]] | None:
    latest_payload, _latest_out_dir, summary_file, execution_context_file = nf._resolve_latest_pipeline_files(task_id)
    if not latest_payload or summary_file is None or execution_context_file is None:
        return None
    summary = nf.read_json(summary_file)
    execution_context = nf.read_json(execution_context_file)
    if not summary or not execution_context:
        return None
    if str(execution_context.get("delivery_profile") or "").strip().lower() != str(delivery_profile).strip().lower():
        return None
    if str(execution_context.get("security_profile") or "").strip().lower() != str(security_profile).strip().lower():
        return None
    current_git = nf.current_git_fingerprint()
    exact_git_match = nf._git_snapshot_matches(execution_context)
    change_scope = (
        {"deterministic_strategy": "reuse-latest", "changed_paths": [], "unsafe_paths": [], "doc_only_delta": True}
        if exact_git_match
        else nf.classify_change_scope_between_snapshots(
            previous_git=execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {},
            current_git=current_git,
        )
    )
    changed_paths = list(change_scope.get("changed_paths") or [])
    if not exact_git_match:
        if not bool(change_scope.get("doc_only_delta")) or len(changed_paths) > nf.FAST_SHIP_SMALL_DIFF_MAX_CHANGED_PATHS:
            return None
    return latest_payload, summary, exact_git_match, change_scope


def derive_needs_fix_fast_agent_timeout_overrides(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    run_agents: list[str],
    diff_mode: str,
    llm_timeout_sec: int,
    agent_timeout_sec: int,
    nf: Any,
) -> tuple[dict[str, int], dict[str, Any]]:
    if str(delivery_profile or "").strip().lower() != "fast-ship":
        return {}, {}
    if str(diff_mode or "").strip().lower() != "summary" or "code-reviewer" not in run_agents:
        return {}, {}
    resolved = _resolve_small_diff_timeout_scope(
        task_id=task_id, delivery_profile=delivery_profile, security_profile=security_profile, nf=nf
    )
    if resolved is None:
        return {}, {}
    latest_payload, summary, exact_git_match, change_scope = resolved

    llm_step = nf.find_pipeline_step_dict(summary, "sc-llm-review")
    llm_summary_path = Path(str(llm_step.get("summary_file") or "")).resolve() if llm_step else None
    if llm_summary_path is None or not llm_summary_path.exists():
        return {}, {}
    llm_summary = nf.read_json(llm_summary_path)
    review_method = llm_summary.get("review_method") if isinstance(llm_summary.get("review_method"), dict) else {}
    required_lenses = review_method.get("required_lenses") if isinstance(review_method.get("required_lenses"), list) else []
    if (
        str(review_method.get("reviewer_mode") or "").strip() != "single-reviewer"
        or required_lenses != ["Spec Compliance", "Edge Case", "Verification Gap"]
    ):
        return {}, {}
    code_reviewer_row = next(
        (
            row
            for row in llm_summary.get("results", [])
            if isinstance(row, dict) and str(row.get("agent") or "").strip() == "code-reviewer"
        ),
        None,
    )
    if not isinstance(code_reviewer_row, dict) or int(code_reviewer_row.get("rc") or 0) != 124:
        return {}, {}

    escalated_timeout = min(int(llm_timeout_sec), max(int(agent_timeout_sec) * 2, int(agent_timeout_sec) + 120))
    if escalated_timeout <= int(agent_timeout_sec):
        return {}, {}
    meta = {
        "reason": "previous_code_reviewer_timeout_small_diff",
        "source_run_id": str(latest_payload.get("run_id") or "").strip(),
        "exact_git_match": bool(exact_git_match),
        "change_scope": change_scope,
    }
    return {"code-reviewer": escalated_timeout}, meta


def _iter_previous_needs_fix_fast_summaries(task_id: str, *, nf: Any) -> list[Path]:
    logs_root = nf.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return []
    return sorted(
        [item for item in logs_root.rglob(f"sc-needs-fix-fast-task-{task_id}/summary.json") if item.is_file()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )


def _collect_recent_timeout_observations(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    diff_mode: str,
    normalized_agents: set[str],
    llm_timeout_sec: int,
    nf: Any,
) -> tuple[int, int, list[str]]:
    matched_timeout_rounds = 0
    recent_observed_timeout_sec = 0
    recent_sources: list[str] = []
    for summary_path in nf._iter_previous_needs_fix_fast_summaries(task_id):
        payload = nf.read_json(summary_path)
        args_payload = payload.get("args") if isinstance(payload.get("args"), dict) else {}
        if str(args_payload.get("delivery_profile") or "").strip().lower() != str(delivery_profile).strip().lower():
            continue
        if str(args_payload.get("security_profile") or "").strip().lower() != str(security_profile).strip().lower():
            continue
        if str(args_payload.get("diff_mode") or "").strip().lower() != str(diff_mode).strip().lower():
            continue
        rounds = payload.get("rounds") if isinstance(payload.get("rounds"), list) else []
        timeline = payload.get("timeline") if isinstance(payload.get("timeline"), list) else []
        for round_item in rounds:
            if not isinstance(round_item, dict) or str(round_item.get("failure_kind") or "").strip() != "timeout-no-summary":
                continue
            timeout_agents = {str(agent).strip() for agent in list(round_item.get("timeout_agents") or []) if str(agent).strip()}
            if normalized_agents and timeout_agents and not timeout_agents.intersection(normalized_agents):
                continue
            round_no = int(round_item.get("round") or 0)
            timeline_step = next(
                (row for row in timeline if isinstance(row, dict) and str(row.get("name") or "").strip() == f"pipeline-llm-round-{round_no}"),
                {},
            )
            observed = int(float(timeline_step.get("duration_sec") or 0)) or int(args_payload.get("llm_timeout_sec") or llm_timeout_sec)
            recent_observed_timeout_sec = max(recent_observed_timeout_sec, observed)
            matched_timeout_rounds += 1
            recent_sources.append(str(summary_path))
            if matched_timeout_rounds >= 3:
                return matched_timeout_rounds, recent_observed_timeout_sec, recent_sources
    return matched_timeout_rounds, recent_observed_timeout_sec, recent_sources


def derive_llm_round_budget_prediction(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    run_agents: list[str],
    diff_mode: str,
    llm_timeout_sec: int,
    agent_timeout_sec: int,
    agent_timeout_overrides: dict[str, int],
    nf: Any,
) -> tuple[int, dict[str, Any]]:
    override_ceiling = max([int(agent_timeout_sec)] + [int(value) for value in agent_timeout_overrides.values() if int(value) > 0])
    predicted_budget_sec = max(int(llm_timeout_sec) + 60, override_ceiling + 120)
    if len(run_agents) > 1:
        predicted_budget_sec += 45 * (len(run_agents) - 1)
    normalized_agents = {str(agent).strip() for agent in run_agents if str(agent).strip()}
    matched_timeout_rounds, recent_observed_timeout_sec, recent_sources = _collect_recent_timeout_observations(
        task_id=task_id,
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        diff_mode=diff_mode,
        normalized_agents=normalized_agents,
        llm_timeout_sec=llm_timeout_sec,
        nf=nf,
    )
    if recent_observed_timeout_sec > 0:
        predicted_budget_sec = max(predicted_budget_sec, recent_observed_timeout_sec + 60)
    meta = {
        "predicted_budget_sec": int(predicted_budget_sec),
        "matched_timeout_rounds": int(matched_timeout_rounds),
        "recent_observed_timeout_sec": int(recent_observed_timeout_sec),
        "agent_timeout_override_applied": bool(agent_timeout_overrides),
        "recent_timeout_sources": recent_sources,
    }
    return int(predicted_budget_sec), meta


def apply_delivery_profile_defaults(args: argparse.Namespace, *, nf: Any) -> argparse.Namespace:
    delivery_profile = nf.resolve_delivery_profile(getattr(args, "delivery_profile", None))
    defaults = nf.profile_needs_fix_fast_defaults(delivery_profile)
    args.delivery_profile = delivery_profile
    args.llm_backend = nf.resolve_llm_backend(getattr(args, "llm_backend", None))
    if not str(getattr(args, "security_profile", "") or "").strip():
        args.security_profile = nf.default_security_profile_for_delivery(delivery_profile)
    if not str(getattr(args, "agents", "") or "").strip():
        args.agents = str(defaults.get("agents") or "code-reviewer")
    if not str(getattr(args, "diff_mode", "") or "").strip():
        args.diff_mode = str(defaults.get("diff_mode") or "summary")
    if args.max_rounds is None:
        args.max_rounds = int(defaults.get("max_rounds", 2) or 2)
    if args.rerun_failing_only is None:
        args.rerun_failing_only = bool(defaults.get("rerun_failing_only", True))
    if args.time_budget_min is None:
        args.time_budget_min = int(defaults.get("time_budget_min", 30) or 30)
    if args.llm_timeout_sec is None:
        args.llm_timeout_sec = int(defaults.get("llm_timeout_sec", 900) or 900)
    if args.agent_timeout_sec is None:
        args.agent_timeout_sec = int(defaults.get("agent_timeout_sec", 240) or 240)
    if args.step_timeout_sec is None:
        args.step_timeout_sec = int(defaults.get("step_timeout_sec", 1800) or 1800)
    if args.min_llm_budget_min is None:
        args.min_llm_budget_min = int(defaults.get("min_llm_budget_min", 10) or 10)
    if bool(getattr(args, "final_pass", False)):
        args.agents = "all"
        args.diff_mode = "full"
        args.skip_sc_test = False
    return args


def _apply_risky_change_profile_floor(
    args: argparse.Namespace,
    *,
    explicit_flags: dict[str, bool],
    change_scope: dict[str, Any] | None,
    nf: Any,
) -> dict[str, Any]:
    decision = nf.derive_delivery_profile_floor(
        delivery_profile=str(args.delivery_profile),
        security_profile=str(args.security_profile),
        change_scope=change_scope,
        explicit_security_profile=bool(explicit_flags.get("security_profile")),
    )
    if not bool(decision.get("applied")):
        return decision
    args.delivery_profile = str(decision.get("delivery_profile") or args.delivery_profile)
    if not bool(explicit_flags.get("security_profile")):
        args.security_profile = str(
            decision.get("security_profile")
            or args.security_profile
            or nf.default_security_profile_for_delivery(str(args.delivery_profile))
        )
    defaults = nf.profile_needs_fix_fast_defaults(str(args.delivery_profile))
    if not bool(explicit_flags.get("agents")):
        args.agents = str(defaults.get("agents") or args.agents)
    if not bool(explicit_flags.get("diff_mode")):
        args.diff_mode = str(defaults.get("diff_mode") or args.diff_mode)
    if not bool(explicit_flags.get("rerun_failing_only")):
        args.rerun_failing_only = bool(defaults.get("rerun_failing_only", args.rerun_failing_only))
    for field in ("max_rounds", "time_budget_min", "llm_timeout_sec", "agent_timeout_sec", "step_timeout_sec", "min_llm_budget_min"):
        if not bool(explicit_flags.get(field)):
            current_val = getattr(args, field)
            setattr(args, field, int(defaults.get(field, current_val) or current_val))
    return decision


def _build_deterministic_cmd(*, py: str, args: argparse.Namespace) -> list[str]:
    cmd = [
        py,
        "-3",
        "scripts/sc/run_review_pipeline.py",
        "--task-id",
        str(args.task_id),
        "--delivery-profile",
        str(args.delivery_profile),
        "--security-profile",
        str(args.security_profile),
        "--fix-through",
        str(args.fix_through),
        "--skip-llm-review",
        "--llm-base",
        str(args.base),
        "--llm-diff-mode",
        str(args.diff_mode),
    ]
    if args.skip_sc_test:
        cmd.append("--skip-test")
    return cmd


def bind_budget_helpers(nf: Any) -> dict[str, Any]:
    return {
        "elapsed_sec": _bind(elapsed_sec, nf),
        "remain_sec": _bind(remain_sec, nf),
        "cap_targeted_single_agent_timeouts": cap_targeted_single_agent_timeouts,
        "derive_needs_fix_fast_agent_timeout_overrides": _bind(derive_needs_fix_fast_agent_timeout_overrides, nf),
        "_iter_previous_needs_fix_fast_summaries": _bind(_iter_previous_needs_fix_fast_summaries, nf),
        "derive_llm_round_budget_prediction": _bind(derive_llm_round_budget_prediction, nf),
        "apply_delivery_profile_defaults": _bind(apply_delivery_profile_defaults, nf),
        "_apply_risky_change_profile_floor": _bind(_apply_risky_change_profile_floor, nf),
        "_build_deterministic_cmd": _build_deterministic_cmd,
    }
