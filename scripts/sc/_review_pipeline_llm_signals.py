#!/usr/bin/env python3
"""LLM reviewer narrowing and agent timeout escalation helpers for run_review_pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from _review_pipeline_common import (
    LLM_REVIEWER_NARROW_ALLOWED_EXACT,
    LLM_REVIEWER_NARROW_ALLOWED_PREFIXES,
    build_step_map,
    normalize_llm_verdict,
    normalize_profile_value,
    read_json,
)


def iter_task_pipeline_candidates(*, current_out_dir: Path, task_id: str, pipe_mod: Any) -> list[Path]:
    logs_root = pipe_mod.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return []
    current_resolved = current_out_dir.resolve()
    candidates = sorted(
        [item for item in logs_root.rglob(f"sc-review-pipeline-task-{task_id}-*") if item.is_dir()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    return [candidate for candidate in candidates if candidate.resolve() != current_resolved]


def load_matching_profile_run(
    candidate: Path,
    *,
    delivery_profile: str,
    security_profile: str,
) -> tuple[Path, dict[str, Any], dict[str, Any]] | None:
    summary_path = candidate / "summary.json"
    execution_context_path = candidate / "execution-context.json"
    if not summary_path.exists() or not execution_context_path.exists():
        return None
    summary = read_json(summary_path)
    execution_context = read_json(execution_context_path)
    if not summary or not execution_context:
        return None
    if normalize_profile_value(execution_context.get("delivery_profile")) != delivery_profile:
        return None
    if normalize_profile_value(execution_context.get("security_profile")) != security_profile:
        return None
    return summary_path, summary, execution_context


def change_scope_allows_llm_reviewer_narrowing(change_scope: dict[str, Any] | None) -> bool:
    scope = change_scope if isinstance(change_scope, dict) else {}
    changed_paths = [
        str(item or "").strip().replace("\\", "/").lower()
        for item in list(scope.get("changed_paths") or [])
        if str(item or "").strip()
    ]
    unsafe_paths = [
        str(item or "").strip().replace("\\", "/").lower()
        for item in list(scope.get("unsafe_paths") or [])
        if str(item or "").strip()
    ]
    if not changed_paths or unsafe_paths:
        return False
    return all(
        path in LLM_REVIEWER_NARROW_ALLOWED_EXACT
        or any(path.startswith(prefix) for prefix in LLM_REVIEWER_NARROW_ALLOWED_PREFIXES)
        for path in changed_paths
    )


def extract_non_ok_llm_agents_from_summary(summary_path: Path | None, planned_agents: list[str]) -> list[str]:
    if summary_path is None or not summary_path.exists():
        return []
    payload = read_json(summary_path)
    results = payload.get("results") if isinstance(payload.get("results"), list) else []
    if not results:
        return []
    planned_set = set(planned_agents)
    hit_agents: list[str] = []
    for row in results:
        if not isinstance(row, dict):
            continue
        agent = str(row.get("agent") or "").strip()
        if not agent or agent not in planned_set:
            continue
        status = str(row.get("status") or "").strip().lower()
        rc = int(row.get("rc") or 0)
        details = row.get("details") if isinstance(row.get("details"), dict) else {}
        if status == "skipped" and str(details.get("reason_code") or "").strip() == "deferred_until_prior_reviewers_clean":
            continue
        verdict = normalize_llm_verdict(str(details.get("verdict") or ""))
        if rc != 0 or status != "ok" or verdict != "OK":
            hit_agents.append(agent)
    return [agent for agent in planned_agents if agent in set(hit_agents)]


def derive_llm_reviewer_subset_from_recent_signals(
    *,
    current_out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    llm_agents: str,
    llm_semantic_gate: str,
    change_scope: dict[str, Any] | None,
    explicit_llm_agents: bool,
    pipe_mod: Any,
) -> dict[str, Any]:
    if explicit_llm_agents:
        return {"applied": False, "reason": "explicit_llm_agents"}
    if str(delivery_profile or "").strip().lower() not in {"playable-ea", "fast-ship"}:
        return {"applied": False, "reason": "profile_not_eligible"}
    if str(llm_semantic_gate or "").strip().lower() == "require":
        return {"applied": False, "reason": "semantic_gate_require"}
    if not change_scope_allows_llm_reviewer_narrowing(change_scope):
        return {"applied": False, "reason": "change_scope_not_eligible"}

    logs_root = pipe_mod.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return {"applied": False, "reason": "logs_missing"}

    planned_agents = pipe_mod.resolve_agents(llm_agents, llm_semantic_gate)
    model_reviewers = [agent for agent in planned_agents if agent not in pipe_mod.DETERMINISTIC_AGENTS]
    if len(model_reviewers) <= 1:
        return {"applied": False, "reason": "single_reviewer_method", "planned_agents": planned_agents}

    for candidate in iter_task_pipeline_candidates(current_out_dir=current_out_dir, task_id=task_id, pipe_mod=pipe_mod):
        matched = load_matching_profile_run(candidate, delivery_profile=delivery_profile, security_profile=security_profile)
        if matched is None:
            continue
        summary_path, summary, execution_context = matched
        step_map = build_step_map(summary)
        if str((step_map.get("sc-test") or {}).get("status") or "").strip().lower() != "ok":
            continue
        if str((step_map.get("sc-acceptance-check") or {}).get("status") or "").strip().lower() != "ok":
            continue
        llm_step = step_map.get("sc-llm-review")
        if not isinstance(llm_step, dict) or pipe_mod._llm_step_is_clean(llm_step):
            continue
        llm_summary_path = pipe_mod._resolve_summary_path(str(llm_step.get("summary_file") or "").strip())
        narrowed_agents = extract_non_ok_llm_agents_from_summary(llm_summary_path, planned_agents)
        if not narrowed_agents or len(narrowed_agents) >= len(planned_agents):
            continue
        return {
            "applied": True,
            "reason": "recent_llm_signals",
            "agents": narrowed_agents,
            "source_run_id": str(execution_context.get("run_id") or "").strip(),
            "source_summary_file": str(summary_path),
            "source_llm_summary_file": str(llm_summary_path) if llm_summary_path is not None else "",
            "planned_agents": planned_agents,
            "change_scope": dict(change_scope or {}),
        }
    return {"applied": False, "reason": "no_recent_subset_candidate"}


def format_agent_timeout_overrides(overrides: dict[str, int]) -> str:
    return ",".join(f"{agent}={int(seconds)}" for agent, seconds in overrides.items() if int(seconds) > 0)


def _collect_candidate_timed_out_agents(
    *,
    summary: dict[str, Any],
    execution_context: dict[str, Any],
    planned_agent_set: set[str],
    llm_agent_timeout_sec: int,
    timed_out_agents: dict[str, int],
    pipe_mod: Any,
) -> None:
    llm_step = build_step_map(summary).get("sc-llm-review")
    if not isinstance(llm_step, dict):
        return
    llm_summary_path = pipe_mod._resolve_summary_path(str(llm_step.get("summary_file") or "").strip())
    if llm_summary_path is None:
        return
    llm_summary = read_json(llm_summary_path)
    review_method = llm_summary.get("review_method") if isinstance(llm_summary.get("review_method"), dict) else {}
    if (
        str(review_method.get("reviewer_mode") or "").strip() != "single-reviewer"
        or review_method.get("required_lenses") != ["Spec Compliance", "Edge Case", "Verification Gap"]
    ):
        return
    llm_context = execution_context.get("llm_review") if isinstance(execution_context.get("llm_review"), dict) else {}
    context_overrides = (
        llm_context.get("agent_timeout_overrides") if isinstance(llm_context.get("agent_timeout_overrides"), dict) else {}
    )
    for result in llm_summary.get("results", []):
        if not isinstance(result, dict):
            continue
        agent = str(result.get("agent") or "").strip()
        if not agent or agent not in planned_agent_set or int(result.get("rc") or 0) != 124:
            continue
        details = result.get("details") if isinstance(result.get("details"), dict) else {}
        prev = (
            int(details.get("agent_timeout_sec") or 0)
            or int(context_overrides.get(agent) or 0)
            or int(llm_context.get("agent_timeout_sec") or 0)
            or int(llm_agent_timeout_sec)
        )
        timed_out_agents[agent] = max(int(timed_out_agents.get(agent) or 0), prev)


def derive_llm_agent_timeout_overrides(
    *,
    current_out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    llm_agents: str,
    llm_semantic_gate: str,
    llm_timeout_sec: int,
    llm_agent_timeout_sec: int,
    pipe_mod: Any,
) -> dict[str, int]:
    planned_agents = pipe_mod.resolve_agents(llm_agents, llm_semantic_gate)
    if not planned_agents or not (pipe_mod.repo_root() / "logs" / "ci").exists():
        return {}
    complexity_bonus = (60 if len(planned_agents) >= 4 else 0) + (
        60 if str(llm_semantic_gate or "").strip().lower() == "require" else 0
    ) + (60 if len(planned_agents) >= 6 else 0)
    escalated_timeout = min(
        int(llm_timeout_sec),
        max(int(llm_agent_timeout_sec) * 2, int(llm_agent_timeout_sec) + 120) + complexity_bonus,
    )
    if escalated_timeout <= int(llm_agent_timeout_sec):
        return {}
    planned_agent_set = set(planned_agents)
    timed_out_agents: dict[str, int] = {}
    for candidate in iter_task_pipeline_candidates(current_out_dir=current_out_dir, task_id=task_id, pipe_mod=pipe_mod):
        matched = load_matching_profile_run(candidate, delivery_profile=delivery_profile, security_profile=security_profile)
        if matched is None:
            continue
        _summary_path, summary, execution_context = matched
        _collect_candidate_timed_out_agents(
            summary=summary,
            execution_context=execution_context,
            planned_agent_set=planned_agent_set,
            llm_agent_timeout_sec=llm_agent_timeout_sec,
            timed_out_agents=timed_out_agents,
            pipe_mod=pipe_mod,
        )
    if not timed_out_agents:
        return {}
    return {
        agent: min(int(llm_timeout_sec), max(escalated_timeout, int(timed_out_agents.get(agent) or 0) + 120))
        for agent in planned_agents
        if agent in timed_out_agents
    }


def bind_llm_signal_helpers(pipe_mod: Any) -> dict[str, Any]:
    return {
        "_change_scope_allows_llm_reviewer_narrowing": change_scope_allows_llm_reviewer_narrowing,
        "_extract_non_ok_llm_agents_from_summary": extract_non_ok_llm_agents_from_summary,
        "_derive_llm_reviewer_subset_from_recent_signals": lambda **kw: derive_llm_reviewer_subset_from_recent_signals(
            **kw, pipe_mod=pipe_mod
        ),
        "_format_agent_timeout_overrides": format_agent_timeout_overrides,
        "_derive_llm_agent_timeout_overrides": lambda **kw: derive_llm_agent_timeout_overrides(**kw, pipe_mod=pipe_mod),
    }
