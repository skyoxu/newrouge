#!/usr/bin/env python3
"""Preflight early-exit, deterministic phase execution, and initial agent selection for sc-needs-fix-fast."""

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


def _write_preflight_exit_summary(
    *,
    args: argparse.Namespace,
    agents: list[str],
    status: str,
    reason: str,
    out_dir: Path,
    script_start: float,
    b_route_active: bool,
    timeline: list[dict[str, Any]],
    default_verdict: str,
    unknown_agents: list[str],
    nf: Any,
    extra_fields: dict[str, Any] | None = None,
) -> None:
    summary: dict[str, Any] = {
        "cmd": "sc-needs-fix-fast",
        "task_id": str(args.task_id),
        "status": status,
        "reason": reason,
        "out_dir": str(out_dir),
        "elapsed_sec": nf.elapsed_sec(script_start),
        "delivery_profile": str(args.delivery_profile),
        "timeline": list(timeline),
        "rounds": [],
        "votes": {agent: [] for agent in agents},
        "final_verdicts": {agent: default_verdict for agent in agents},
        "final_needs_fix_agents": [],
        "final_unknown_agents": list(unknown_agents),
    }
    if extra_fields:
        summary.update(extra_fields)
    nf._write_summary(out_dir, summary, b_route_active=b_route_active)
    print(f"SC_NEEDS_FIX_FAST status={status} out={out_dir}")


def _try_preflight_early_exit(
    *,
    args: argparse.Namespace,
    agents: list[str],
    script_start: float,
    out_dir: Path,
    b_route_active: bool,
    timeline: list[dict[str, Any]],
    nf: Any,
) -> tuple[int | None, dict[str, Any]]:
    clean_skip = nf.try_skip_when_latest_pipeline_already_clean(
        task_id=str(args.task_id),
        delivery_profile=str(args.delivery_profile),
        security_profile=str(args.security_profile),
        out_dir=out_dir,
        script_start=script_start,
        budget_min=args.time_budget_min,
    )
    if clean_skip is not None:
        scope = clean_skip.get("change_scope") if isinstance(clean_skip.get("change_scope"), dict) else {}
        _write_preflight_exit_summary(
            args=args, agents=agents, status="ok", reason="latest_pipeline_already_clean",
            out_dir=out_dir, script_start=script_start, b_route_active=b_route_active,
            timeline=[clean_skip], default_verdict="OK", unknown_agents=[], nf=nf,
            extra_fields={"change_scope": scope},
        )
        return 0, {}

    if bool(args.final_pass):
        return None, {}

    stop_loss_step = nf.try_stop_when_latest_llm_unknown_without_anchor_fix(
        task_id=str(args.task_id),
        delivery_profile=str(args.delivery_profile),
        security_profile=str(args.security_profile),
        out_dir=out_dir,
        script_start=script_start,
        budget_min=args.time_budget_min,
    )
    if stop_loss_step is not None:
        scope = stop_loss_step.get("change_scope") if isinstance(stop_loss_step.get("change_scope"), dict) else {}
        _write_preflight_exit_summary(
            args=args, agents=agents, status="indeterminate", reason="no_anchor_fix_for_previous_llm_unknown",
            out_dir=out_dir, script_start=script_start, b_route_active=b_route_active,
            timeline=[stop_loss_step], default_verdict="Unknown", unknown_agents=list(agents), nf=nf,
            extra_fields={"change_scope": scope},
        )
        return 1, {}

    route_payload = nf._run_chapter6_route_preflight(
        task_id=str(args.task_id), out_dir=out_dir, fix_through=str(args.fix_through)
    )
    if not route_payload:
        return None, {}
    proceed = str(route_payload.get("preferred_lane") or "").strip() == "run-6.8"
    timeline.append(
        nf._build_chapter6_route_step(
            payload=route_payload, script_start=script_start, budget_min=args.time_budget_min, proceed=proceed
        )
    )
    if proceed:
        return None, route_payload
    status, reason, exit_code = nf._chapter6_route_stop_outcome(route_payload)
    residual = route_payload.get("residual_recording") if isinstance(route_payload.get("residual_recording"), dict) else {}
    _write_preflight_exit_summary(
        args=args, agents=agents, status=status, reason=reason,
        out_dir=out_dir, script_start=script_start, b_route_active=b_route_active,
        timeline=timeline, default_verdict="OK" if status == "ok" else "Unknown",
        unknown_agents=[] if status == "ok" else list(agents), nf=nf,
        extra_fields={"route_preflight": route_payload, "residual_recording": residual},
    )
    return exit_code, route_payload


def _plan_deterministic_phase(
    *,
    args: argparse.Namespace,
    explicit_flags: dict[str, bool],
    script_start: float,
    out_dir: Path,
    py: str,
    nf: Any,
) -> tuple[list[str], dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    deterministic_cmd = nf._build_deterministic_cmd(py=py, args=args)
    profile_floor_decision = {
        "applied": False,
        "delivery_profile": str(args.delivery_profile),
        "security_profile": str(args.security_profile),
        "reason": "",
    }
    if bool(args.final_pass):
        plan = {"mode": "full-pipeline", "change_scope": {"reason": "final-pass"}, "final_pass": True}
        return deterministic_cmd, profile_floor_decision, plan, None

    plan = nf.resolve_deterministic_execution_plan(
        task_id=str(args.task_id),
        delivery_profile=str(args.delivery_profile),
        security_profile=str(args.security_profile),
        planned_cmd=deterministic_cmd,
    )
    profile_floor_decision = nf._apply_risky_change_profile_floor(
        args,
        explicit_flags=explicit_flags,
        change_scope=plan.get("change_scope") if isinstance(plan.get("change_scope"), dict) else {},
    )
    if bool(profile_floor_decision.get("applied")):
        deterministic_cmd = nf._build_deterministic_cmd(py=py, args=args)
        plan = nf.resolve_deterministic_execution_plan(
            task_id=str(args.task_id),
            delivery_profile=str(args.delivery_profile),
            security_profile=str(args.security_profile),
            planned_cmd=deterministic_cmd,
        )
    reused = nf.try_reuse_latest_deterministic_step(
        task_id=str(args.task_id),
        delivery_profile=str(args.delivery_profile),
        security_profile=str(args.security_profile),
        skip_sc_test=bool(args.skip_sc_test),
        planned_cmd=deterministic_cmd,
        out_dir=out_dir,
        script_start=script_start,
        budget_min=args.time_budget_min,
    )
    return deterministic_cmd, profile_floor_decision, plan, reused


def _execute_deterministic_phase(
    *,
    args: argparse.Namespace,
    explicit_flags: dict[str, bool],
    script_start: float,
    out_dir: Path,
    py: str,
    nf: Any,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    deterministic_cmd, profile_floor, plan, det_step = _plan_deterministic_phase(
        args=args, explicit_flags=explicit_flags, script_start=script_start, out_dir=out_dir, py=py, nf=nf
    )
    if det_step is not None:
        print(f"[needs-fix-fast] step: reuse deterministic pipeline run_id={det_step['reused_run_id']}")
        return profile_floor, plan, det_step

    mode = str(plan.get("mode") or "").strip()
    minimal_reuse = None
    if (not bool(args.final_pass)) and mode == "minimal-acceptance":
        minimal_reuse = nf.try_reuse_matching_minimal_acceptance_step(
            task_id=str(args.task_id),
            delivery_profile=str(args.delivery_profile),
            security_profile=str(args.security_profile),
            planned_cmd=list(plan.get("cmd") or []),
            out_dir=out_dir,
            change_scope=plan.get("change_scope") if isinstance(plan.get("change_scope"), dict) else {},
            script_start=script_start,
            budget_min=args.time_budget_min,
        )
    if minimal_reuse is not None:
        print("[needs-fix-fast] step: reuse minimal acceptance subset by change fingerprint")
        return profile_floor, plan, minimal_reuse
    if mode == "minimal-acceptance":
        print("[needs-fix-fast] step: run minimal acceptance subset")
        det_step = nf.run_step(
            name="pipeline-deterministic-minimal-acceptance",
            cmd=list(plan.get("cmd") or []),
            out_dir=out_dir,
            timeout_sec=args.step_timeout_sec,
            script_start=script_start,
            budget_min=args.time_budget_min,
        )
        return profile_floor, plan, det_step

    print("[needs-fix-fast] step: run_review_pipeline deterministic gates")
    det_step = nf.run_step(
        name="pipeline-deterministic",
        cmd=deterministic_cmd,
        out_dir=out_dir,
        timeout_sec=args.step_timeout_sec,
        script_start=script_start,
        budget_min=args.time_budget_min,
    )
    return profile_floor, plan, det_step


def _select_initial_round_agents(
    *,
    args: argparse.Namespace,
    agents: list[str],
    deterministic_plan: dict[str, Any],
    nf: Any,
) -> tuple[list[str], str]:
    if bool(args.final_pass):
        return list(agents), "final-pass"
    run_agents, source = nf.infer_initial_run_agents(str(args.task_id), list(agents))
    run_agents, source = nf.prefer_precise_llm_summary_agents(
        task_id=str(args.task_id),
        delivery_profile=str(args.delivery_profile),
        diff_mode=str(args.diff_mode),
        configured_agents=list(agents),
        current_agents=list(run_agents),
        current_source=source,
    )
    return nf.prefer_targeted_agents_by_change_scope(
        configured_agents=list(agents),
        current_agents=list(run_agents),
        current_source=source,
        change_scope=deterministic_plan.get("change_scope") if isinstance(deterministic_plan.get("change_scope"), dict) else {},
    )


def bind_preflight_helpers(nf: Any) -> dict[str, Any]:
    return {
        "_try_preflight_early_exit": _bind(_try_preflight_early_exit, nf),
        "_execute_deterministic_phase": _bind(_execute_deterministic_phase, nf),
        "_select_initial_round_agents": _bind(_select_initial_round_agents, nf),
    }
