#!/usr/bin/env python3
"""Rerun guards, failure fingerprinting, and Chapter 6 route stop-loss helpers."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from _review_pipeline_common import build_step_map, read_json
from _review_pipeline_llm_signals import iter_task_pipeline_candidates, load_matching_profile_run


def normalize_failure_fragment(value: Any, *, limit: int = 160) -> str:
    text = " ".join(str(value or "").strip().split())
    return text[:limit]


def derive_sc_test_failure_fingerprint_from_payload(payload: dict[str, Any]) -> str:
    steps = payload.get("steps") if isinstance(payload.get("steps"), list) else []
    for step in steps:
        if not isinstance(step, dict) or str(step.get("status") or "").strip().lower() != "fail":
            continue
        parts = [
            "sc-test",
            normalize_failure_fragment(step.get("name")),
            str(int(step.get("rc") or 0)),
            normalize_failure_fragment(step.get("reason")),
            normalize_failure_fragment(step.get("error")),
        ]
        while parts and not parts[-1]:
            parts.pop()
        return "|".join(parts)
    status = normalize_failure_fragment(payload.get("status"))
    return f"sc-test|summary|{status}" if status else ""


def resolve_sc_test_failure_fingerprint(step: dict[str, Any], *, pipe_mod: Any) -> str:
    summary_path = pipe_mod._resolve_summary_path(str(step.get("summary_file") or "").strip())
    if summary_path is not None:
        fingerprint = derive_sc_test_failure_fingerprint_from_payload(read_json(summary_path))
        if fingerprint:
            return fingerprint
    parts = [
        "sc-test",
        normalize_failure_fragment(step.get("name")),
        str(int(step.get("rc") or 0)),
        normalize_failure_fragment(step.get("status")),
    ]
    return "|".join(parts)


def find_recent_deterministic_green_llm_not_clean_run(
    *,
    current_out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    git_fingerprint: dict[str, Any],
    pipe_mod: Any,
) -> dict[str, Any] | None:
    current_head = str(git_fingerprint.get("head") or "").strip()
    current_status = sorted([str(line).rstrip() for line in (git_fingerprint.get("status_short") or []) if str(line).strip()])
    for candidate in iter_task_pipeline_candidates(current_out_dir=current_out_dir, task_id=task_id, pipe_mod=pipe_mod):
        matched = load_matching_profile_run(candidate, delivery_profile=delivery_profile, security_profile=security_profile)
        if matched is None:
            continue
        summary_path, summary, execution_context = matched
        git_info = execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {}
        previous_status = sorted([str(line).rstrip() for line in (git_info.get("status_short") or []) if str(line).strip()])
        exact_match = str(git_info.get("head") or "").strip() == current_head and previous_status == current_status
        change_scope = (
            {"deterministic_strategy": "reuse-latest", "changed_paths": [], "unsafe_paths": []}
            if exact_match
            else pipe_mod.classify_change_scope_between_snapshots(previous_git=git_info, current_git=git_fingerprint)
        )
        if not exact_match and str(delivery_profile or "").strip().lower() == "standard":
            continue
        if not exact_match and str(change_scope.get("deterministic_strategy") or "").strip() != "reuse-latest":
            continue
        step_map = build_step_map(summary)
        if str((step_map.get("sc-test") or {}).get("status") or "").strip().lower() != "ok":
            continue
        if str((step_map.get("sc-acceptance-check") or {}).get("status") or "").strip().lower() != "ok":
            continue
        llm_step = step_map.get("sc-llm-review")
        if not isinstance(llm_step, dict):
            continue
        if str(llm_step.get("status") or "").strip().lower() == "ok" and pipe_mod._llm_step_is_clean(llm_step):
            continue
        return {
            "kind": "deterministic_green_llm_not_clean",
            "blocked": True,
            "recommended_path": "llm-only",
            "source_run_id": str(execution_context.get("run_id") or "").strip(),
            "source_out_dir": str(candidate),
            "source_summary_path": str(summary_path),
            "exact_git_match": bool(exact_match),
            "change_scope": change_scope,
            "llm_step_status": str(llm_step.get("status") or "").strip().lower(),
        }
    return None


def find_repeated_deterministic_failure_guard(
    *,
    current_out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    pipe_mod: Any,
) -> dict[str, Any] | None:
    matches: list[dict[str, Any]] = []
    for candidate in iter_task_pipeline_candidates(current_out_dir=current_out_dir, task_id=task_id, pipe_mod=pipe_mod):
        matched = load_matching_profile_run(candidate, delivery_profile=delivery_profile, security_profile=security_profile)
        if matched is None:
            continue
        summary_path, summary, execution_context = matched
        sc_test_step = build_step_map(summary).get("sc-test")
        if not isinstance(sc_test_step, dict) or str(sc_test_step.get("status") or "").strip().lower() != "fail":
            continue
        fingerprint = pipe_mod._resolve_sc_test_failure_fingerprint(sc_test_step)
        if not fingerprint:
            continue
        matches.append(
            {
                "run_id": str(execution_context.get("run_id") or "").strip(),
                "out_dir": str(candidate),
                "summary_path": str(summary_path),
                "fingerprint": fingerprint,
            }
        )
        if len(matches) >= 2:
            break
    if len(matches) < 2 or str(matches[0].get("fingerprint") or "") != str(matches[1].get("fingerprint") or ""):
        return None
    return {
        "kind": "repeat_deterministic_failure",
        "blocked": True,
        "recommended_path": "fix-before-rerun",
        "fingerprint": str(matches[0].get("fingerprint") or ""),
        "recent_runs": matches,
    }


def find_repeated_review_needs_fix_guard(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    pipe_mod: Any,
) -> dict[str, Any] | None:
    recent_failure_summary = pipe_mod.collect_recent_failure_summary(
        task_id=task_id,
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        root=pipe_mod.repo_root(),
        limit=3,
    )
    if not bool(recent_failure_summary.get("stop_full_rerun_recommended")):
        return None
    latest_family = str(recent_failure_summary.get("latest_failure_family") or "").strip()
    if not latest_family.startswith("review-needs-fix|"):
        return None
    same_family_count = int(recent_failure_summary.get("same_family_count") or 0)
    if same_family_count < 2:
        return None
    return {
        "kind": "repeat_review_needs_fix",
        "blocked": True,
        "recommended_path": "needs-fix-fast",
        "family": latest_family,
        "same_family_count": same_family_count,
        "same_family_run_ids": [
            str(item).strip()
            for item in list(recent_failure_summary.get("same_family_run_ids") or [])
            if str(item).strip()
        ],
        "allow_override_flag": "--allow-full-rerun",
    }


def derive_chapter6_route_guard(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    pipe_mod: Any,
) -> dict[str, Any] | None:
    del delivery_profile, security_profile
    python_dir = pipe_mod.repo_root() / "scripts" / "python"
    if str(python_dir) not in sys.path:
        sys.path.insert(0, str(python_dir))
    try:
        from chapter6_route import route_chapter6  # noqa: WPS433

        _rc, payload = route_chapter6(repo_root=pipe_mod.repo_root(), task_id=task_id, record_residual=False)
    except Exception:
        return None
    if not isinstance(payload, dict) or not str(payload.get("run_id") or "").strip():
        return None
    preferred_lane = str(payload.get("preferred_lane") or "").strip()
    if preferred_lane in {"", "run-6.7"}:
        return None
    return {
        "kind": f"chapter6_route_{preferred_lane.replace('-', '_')}",
        "blocked": True,
        "recommended_path": preferred_lane,
    }


def _select_candidate_rerun_guard(
    *,
    args: Any,
    out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    current_git: dict[str, Any],
    skip_deterministic: bool,
    pipe_mod: Any,
) -> dict[str, Any] | None:
    if skip_deterministic:
        return pipe_mod._find_repeated_review_needs_fix_guard(
            task_id=task_id, delivery_profile=delivery_profile, security_profile=security_profile
        )
    rerun_guard = pipe_mod._find_recent_deterministic_green_llm_not_clean_run(
        current_out_dir=out_dir,
        task_id=task_id,
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        git_fingerprint=current_git,
    )
    if rerun_guard is None:
        repeat_guard = pipe_mod._find_repeated_deterministic_failure_guard(
            current_out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile, security_profile=security_profile
        )
        if repeat_guard is not None:
            if bool(args.allow_repeat_deterministic_failures):
                repeat_guard = {**repeat_guard, "blocked": False, "override": "allow-repeat-deterministic-failures"}
            rerun_guard = repeat_guard
    if rerun_guard is None:
        rerun_guard = pipe_mod._derive_chapter6_route_guard(
            task_id=task_id, delivery_profile=delivery_profile, security_profile=security_profile
        )
    return rerun_guard


def resolve_active_rerun_guard(
    *,
    args: Any,
    diagnostics: dict[str, Any],
    out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    current_git: dict[str, Any],
    skip_deterministic: bool,
    pipe_mod: Any,
) -> tuple[dict[str, Any] | None, bool]:
    force_full_rerun = False
    rerun_guard = _select_candidate_rerun_guard(
        args=args,
        out_dir=out_dir,
        task_id=task_id,
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        current_git=current_git,
        skip_deterministic=skip_deterministic,
        pipe_mod=pipe_mod,
    )
    if rerun_guard is not None:
        if bool(args.allow_full_rerun) and str(rerun_guard.get("kind") or "").strip() != "repeat_deterministic_failure":
            rerun_guard = {**rerun_guard, "blocked": False, "override": "allow-full-rerun"}
            force_full_rerun = True
        diagnostics["rerun_guard"] = rerun_guard
    else:
        diagnostics.pop("rerun_guard", None)
        cs_guard = diagnostics.get("change_scope_ceiling") if isinstance(diagnostics.get("change_scope_ceiling"), dict) else None
        if cs_guard is not None:
            if bool(args.allow_large_change_scope_rerun):
                cs_guard = {**cs_guard, "blocked": False, "override": "allow-large-change-scope-rerun"}
            diagnostics["rerun_guard"] = cs_guard
    active_guard = diagnostics.get("rerun_guard") if isinstance(diagnostics.get("rerun_guard"), dict) else None
    rerun_forbidden = pipe_mod._derive_rerun_forbidden_payload(active_guard)
    if rerun_forbidden is not None:
        diagnostics["rerun_forbidden"] = rerun_forbidden
    else:
        diagnostics.pop("rerun_forbidden", None)
    return active_guard, force_full_rerun


def block_on_active_rerun_guard(
    *,
    session: Any,
    active_guard: dict[str, Any],
    out_dir: Path,
    task_id: str,
    run_id: str,
    current_turn_id: str,
    current_turn_seq: int,
    delivery_profile: str,
    security_profile: str,
    pipe_mod: Any,
) -> int:
    reason = f"rerun_blocked:{str(active_guard.get('kind') or 'guard').strip()}"
    session.summary["status"] = "fail"
    session.summary["reason"] = reason
    session.marathon_state["status"] = "stopped"
    session.marathon_state["stop_reason"] = reason
    pipe_mod.append_run_event(
        out_dir=out_dir,
        event="rerun_blocked",
        task_id=task_id,
        run_id=run_id,
        turn_id=current_turn_id,
        turn_seq=current_turn_seq,
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        status="fail",
        details=dict(active_guard),
    )
    if not session.persist():
        return 2
    pipe_mod.append_run_event(
        out_dir=out_dir,
        event="run_completed",
        task_id=task_id,
        run_id=run_id,
        turn_id=current_turn_id,
        turn_seq=current_turn_seq,
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        status="fail",
        details={"agent_review_mode": "skip", "blocked": True},
    )
    print(f"SC_REVIEW_PIPELINE status={session.summary['status']} out={out_dir}")
    return 1


def bind_guard_helpers(pipe_mod: Any) -> dict[str, Any]:
    return {
        "_normalize_failure_fragment": normalize_failure_fragment,
        "_derive_sc_test_failure_fingerprint_from_payload": derive_sc_test_failure_fingerprint_from_payload,
        "_resolve_sc_test_failure_fingerprint": lambda step: resolve_sc_test_failure_fingerprint(step, pipe_mod=pipe_mod),
        "_find_recent_deterministic_green_llm_not_clean_run": lambda **kw: find_recent_deterministic_green_llm_not_clean_run(
            **kw, pipe_mod=pipe_mod
        ),
        "_find_repeated_deterministic_failure_guard": lambda **kw: find_repeated_deterministic_failure_guard(
            **kw, pipe_mod=pipe_mod
        ),
        "_find_repeated_review_needs_fix_guard": lambda **kw: find_repeated_review_needs_fix_guard(**kw, pipe_mod=pipe_mod),
        "_derive_chapter6_route_guard": lambda **kw: derive_chapter6_route_guard(**kw, pipe_mod=pipe_mod),
    }
