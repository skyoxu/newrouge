#!/usr/bin/env python3
"""LLM round execution loop and final closure summary assembly for sc-needs-fix-fast."""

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


def _record_budget_shortfall(
    *,
    args: argparse.Namespace,
    round_no: int,
    remaining: int,
    out_dir: Path,
    script_start: float,
    b_route_active: bool,
    timeline: list[dict[str, Any]],
    rounds: list[dict[str, Any]],
    error_code: str,
    step_extra: dict[str, Any],
    summary_extra: dict[str, Any] | None,
    nf: Any,
) -> int | None:
    timeline.append(
        {
            "name": f"pipeline-llm-round-{round_no}",
            "status": "fail",
            "rc": 124,
            "duration_sec": 0,
            "remaining_before_sec": int(remaining),
            "remaining_after_sec": int(remaining),
            "cmd": [],
            "log_file": "",
            "reported_out_dir": "",
            "summary_file": "",
            "error": error_code,
            **step_extra,
        }
    )
    if rounds:
        return None
    summary: dict[str, Any] = {
        "cmd": "sc-needs-fix-fast",
        "task_id": str(args.task_id),
        "status": "fail",
        "reason": "insufficient_llm_budget_before_llm",
        "out_dir": str(out_dir),
        "timeline": timeline,
        "elapsed_sec": nf.elapsed_sec(script_start),
        "delivery_profile": str(args.delivery_profile),
    }
    if summary_extra:
        summary.update(summary_extra)
    nf._write_summary(out_dir, summary, b_route_active=b_route_active)
    print(f"SC_NEEDS_FIX_FAST status=fail out={out_dir}")
    return 1


def _prepare_llm_round_budget(
    *,
    args: argparse.Namespace,
    round_no: int,
    run_agents: list[str],
    initial_agent_source: str,
    explicit_flags: dict[str, bool],
    script_start: float,
    out_dir: Path,
    b_route_active: bool,
    timeline: list[dict[str, Any]],
    rounds: list[dict[str, Any]],
    llm_budget_prediction_history: list[dict[str, Any]],
    nf: Any,
) -> tuple[str, int | None, tuple[int, int, dict[str, int], dict[str, Any]] | None]:
    remaining = nf.remain_sec(script_start, args.time_budget_min)
    if remaining <= 0:
        return "break", None, None
    if remaining < int(args.min_llm_budget_min) * 60:
        rc = _record_budget_shortfall(
            args=args, round_no=round_no, remaining=remaining, out_dir=out_dir,
            script_start=script_start, b_route_active=b_route_active, timeline=timeline, rounds=rounds,
            error_code="insufficient_llm_budget", step_extra={"min_llm_budget_min": int(args.min_llm_budget_min)},
            summary_extra=None, nf=nf,
        )
        return ("return", rc, None) if rc is not None else ("break", None, None)

    llm_timeout = max(120, min(args.llm_timeout_sec, remaining))
    agent_timeout = max(60, min(args.agent_timeout_sec, llm_timeout))
    llm_timeout, agent_timeout = nf.cap_targeted_single_agent_timeouts(
        run_agents=list(run_agents),
        current_source=initial_agent_source,
        llm_timeout_sec=llm_timeout,
        agent_timeout_sec=agent_timeout,
        explicit_llm_timeout=bool(explicit_flags.get("llm_timeout_sec")),
        explicit_agent_timeout=bool(explicit_flags.get("agent_timeout_sec")),
        final_pass=bool(args.final_pass),
    )
    overrides, override_meta = nf.derive_needs_fix_fast_agent_timeout_overrides(
        task_id=str(args.task_id),
        delivery_profile=str(args.delivery_profile),
        security_profile=str(args.security_profile),
        run_agents=list(run_agents),
        diff_mode=str(args.diff_mode),
        llm_timeout_sec=llm_timeout,
        agent_timeout_sec=agent_timeout,
    )
    predicted_sec, prediction = nf.derive_llm_round_budget_prediction(
        task_id=str(args.task_id),
        delivery_profile=str(args.delivery_profile),
        security_profile=str(args.security_profile),
        run_agents=list(run_agents),
        diff_mode=str(args.diff_mode),
        llm_timeout_sec=llm_timeout,
        agent_timeout_sec=agent_timeout,
        agent_timeout_overrides=overrides,
    )
    prediction = {**prediction, "round": round_no, "remaining_before_sec": int(remaining), "agents": list(run_agents)}
    llm_budget_prediction_history.append(prediction)
    if remaining < int(predicted_sec):
        rc = _record_budget_shortfall(
            args=args, round_no=round_no, remaining=remaining, out_dir=out_dir,
            script_start=script_start, b_route_active=b_route_active, timeline=timeline, rounds=rounds,
            error_code="predicted_insufficient_llm_budget",
            step_extra={"predicted_budget_sec": int(predicted_sec), "budget_prediction": prediction},
            summary_extra={"llm_budget_prediction_history": llm_budget_prediction_history},
            nf=nf,
        )
        return ("return", rc, None) if rc is not None else ("break", None, None)
    return "ok", None, (llm_timeout, agent_timeout, overrides, override_meta)


def _build_llm_round_cmd(
    *,
    py: str,
    args: argparse.Namespace,
    run_agents: list[str],
    llm_timeout: int,
    agent_timeout: int,
    overrides: dict[str, int],
    nf: Any,
) -> list[str]:
    cmd = [
        py, "-3", "scripts/sc/run_review_pipeline.py",
        "--task-id", str(args.task_id),
        "--delivery-profile", str(args.delivery_profile),
        "--security-profile", str(args.security_profile),
        "--fix-through", str(args.fix_through),
        "--skip-test", "--skip-acceptance",
        "--review-template", str(args.review_template),
        "--llm-backend", str(args.llm_backend),
        "--llm-agents", ",".join(run_agents),
        "--llm-diff-mode", str(args.diff_mode),
        "--llm-base", str(args.base),
        "--llm-timeout-sec", str(llm_timeout),
        "--llm-agent-timeout-sec", str(agent_timeout),
    ]
    if overrides:
        cmd += ["--llm-agent-timeouts", nf.format_agent_timeout_overrides(overrides)]
    return cmd


def _evaluate_llm_round_result(
    *,
    round_no: int,
    args: argparse.Namespace,
    run_agents: list[str],
    initial_agent_source: str,
    llm_step: dict[str, Any],
    overrides: dict[str, int],
    override_meta: dict[str, Any],
    override_history: list[dict[str, Any]],
    votes: dict[str, list[str]],
    out_dir: Path,
    nf: Any,
) -> dict[str, Any]:
    agent_source = initial_agent_source if round_no == 1 else ("previous-round-needs-fix" if args.rerun_failing_only else "configured-defaults")
    round_result: dict[str, Any] = {
        "round": round_no,
        "round_index": round_no,
        "status": str(llm_step.get("status") or ""),
        "agents": list(run_agents),
        "run_agents": list(run_agents),
        "agent_source": agent_source,
        "rc": llm_step["rc"],
        "remaining_before_sec": int(llm_step.get("remaining_before_sec") or 0),
        "remaining_after_sec": int(llm_step.get("remaining_after_sec") or 0),
        "reported_out_dir": str(llm_step.get("reported_out_dir") or ""),
        "log_file": str(llm_step.get("log_file") or ""),
        "summary_file": "",
        "verdicts": {},
        "needs_fix_agents": [],
        "timeout_agents": [],
    }
    if overrides:
        round_result["agent_timeout_overrides"] = overrides
        round_result["agent_timeout_override_reason"] = override_meta
        override_history.append({"round": round_no, "overrides": overrides, "reason": override_meta})

    pipeline_summary = Path(llm_step["summary_file"]) if llm_step["summary_file"] else None
    llm_child = nf.find_pipeline_step(pipeline_summary, "sc-llm-review") if (pipeline_summary and pipeline_summary.exists()) else {}
    llm_summary = Path(str(llm_child.get("summary_file") or "")) if llm_child else None
    round_result["summary_file"] = str(llm_summary) if (llm_summary and llm_summary.exists()) else ""

    verdicts: dict[str, str] = {}
    if llm_step["rc"] == 0 and llm_summary and llm_summary.exists():
        verdicts = nf.parse_llm_verdicts(llm_summary)
        if llm_summary.parent.exists():
            nf.copy_llm_round_artifacts(llm_summary.parent, out_dir, round_no)

    for agent in run_agents:
        verdict = nf.normalize_verdict(verdicts.get(agent))
        votes.setdefault(agent, []).append(verdict)
        round_result["verdicts"][agent] = verdict
    step_rc = int(llm_step.get("rc") or 0)
    timeout_agents = sorted([a for a in run_agents if step_rc == 124 and round_result["verdicts"].get(a) == "Unknown"])
    round_result["timeout_agents"] = timeout_agents
    if timeout_agents and not round_result["summary_file"]:
        round_result["failure_kind"] = "timeout-no-summary"
    elif not timeout_agents and step_rc == 124:
        round_result["failure_kind"] = "timeout"

    round_result["needs_fix_agents"] = [a for a, v in round_result["verdicts"].items() if v == "Needs Fix"]
    round_result["needs_fix_signature"] = nf._round_needs_fix_signature(round_result)
    round_result["verdict"] = nf._round_verdict(round_result["verdicts"], rc=step_rc)
    return round_result


def _run_llm_rounds_loop(
    *,
    args: argparse.Namespace,
    explicit_flags: dict[str, bool],
    agents: list[str],
    run_agents: list[str],
    initial_source: str,
    participating_agents: set[str],
    script_start: float,
    out_dir: Path,
    b_route_active: bool,
    rec_handle: Any,
    timeline: list[dict[str, Any]],
    rounds: list[dict[str, Any]],
    override_history: list[dict[str, Any]],
    prediction_history: list[dict[str, Any]],
    votes: dict[str, list[str]],
    nf: Any,
) -> tuple[int | None, list[str], dict[str, Any]]:
    stop_loss: dict[str, Any] = {"triggered": False}
    for round_no in range(1, args.max_rounds + 1):
        if rec_handle is not None:
            rec_handle.revalidate_boundary(f"round_{round_no}", model_invocation=True, file_write=True)
        if not run_agents:
            break
        action, short_rc, budget_cfg = _prepare_llm_round_budget(
            args=args, round_no=round_no, run_agents=run_agents, initial_agent_source=initial_source,
            explicit_flags=explicit_flags, script_start=script_start, out_dir=out_dir, b_route_active=b_route_active,
            timeline=timeline, rounds=rounds, llm_budget_prediction_history=prediction_history, nf=nf,
        )
        if action == "return" and short_rc is not None:
            return short_rc, run_agents, stop_loss
        if action == "break" or budget_cfg is None:
            break
        llm_timeout, agent_timeout, overrides, override_meta = budget_cfg
        llm_cmd = _build_llm_round_cmd(
            py=args.python, args=args, run_agents=run_agents,
            llm_timeout=llm_timeout, agent_timeout=agent_timeout, overrides=overrides, nf=nf,
        )
        print(f"[needs-fix-fast] step: run_review_pipeline llm round={round_no} agents={','.join(run_agents)}")
        llm_step = nf.run_step(
            name=f"pipeline-llm-round-{round_no}", cmd=llm_cmd, out_dir=out_dir,
            timeout_sec=min(args.step_timeout_sec, llm_timeout + 60),
            script_start=script_start, budget_min=args.time_budget_min,
        )
        timeline.append(llm_step)
        round_result = _evaluate_llm_round_result(
            round_no=round_no, args=args, run_agents=run_agents, initial_agent_source=initial_source,
            llm_step=llm_step, overrides=overrides, override_meta=override_meta,
            override_history=override_history, votes=votes, out_dir=out_dir, nf=nf,
        )
        rounds.append(round_result)
        if len(rounds) >= 2:
            prev_sig = rounds[-2].get("needs_fix_signature") if isinstance(rounds[-2].get("needs_fix_signature"), list) else []
            curr_sig = rounds[-1].get("needs_fix_signature") if isinstance(rounds[-1].get("needs_fix_signature"), list) else []
            if prev_sig and curr_sig and prev_sig == curr_sig:
                stop_loss = {"triggered": True, "kind": "repeated-needs-fix-signature", "round": round_no, "signature": curr_sig}
                break
        needs_fix_agents = round_result["needs_fix_agents"]
        if not needs_fix_agents or round_no >= args.max_rounds:
            break
        run_agents = needs_fix_agents if args.rerun_failing_only else list(agents)
        participating_agents.update(run_agents)
    return None, run_agents, stop_loss


def _execute_needs_fix_fast_under_recovery(
    *,
    args: argparse.Namespace,
    explicit_flags: dict[str, bool],
    agents: list[str],
    script_start: float,
    out_dir: Path,
    b_route_active: bool,
    rec_handle: Any,
    nf: Any,
) -> int:
    timeline: list[dict[str, Any]] = []
    early_rc, route_payload = nf._try_preflight_early_exit(
        args=args, agents=agents, script_start=script_start, out_dir=out_dir,
        b_route_active=b_route_active, timeline=timeline,
    )
    if early_rc is not None:
        return early_rc

    profile_floor, det_plan, det_step = nf._execute_deterministic_phase(
        args=args, explicit_flags=explicit_flags, script_start=script_start, out_dir=out_dir, py=args.python,
    )
    timeline.append(det_step)
    if det_step["rc"] != 0:
        fail_summary = {
            "cmd": "sc-needs-fix-fast", "task_id": str(args.task_id), "status": "fail",
            "reason": "deterministic_gate_failed_pipeline", "out_dir": str(out_dir),
            "timeline": timeline, "elapsed_sec": nf.elapsed_sec(script_start),
        }
        nf._write_summary(out_dir, fail_summary, b_route_active=b_route_active)
        print(f"SC_NEEDS_FIX_FAST status=fail out={out_dir}")
        return 1

    votes: dict[str, list[str]] = {agent: [] for agent in agents}
    rounds: list[dict[str, Any]] = []
    override_history: list[dict[str, Any]] = []
    prediction_history: list[dict[str, Any]] = []
    run_agents, initial_source = nf._select_initial_round_agents(args=args, agents=agents, deterministic_plan=det_plan)
    participating_agents: set[str] = set(run_agents)
    short_rc, run_agents, stop_loss = _run_llm_rounds_loop(
        args=args, explicit_flags=explicit_flags, agents=agents, run_agents=run_agents,
        initial_source=initial_source, participating_agents=participating_agents,
        script_start=script_start, out_dir=out_dir, b_route_active=b_route_active,
        rec_handle=rec_handle, timeline=timeline, rounds=rounds,
        override_history=override_history, prediction_history=prediction_history,
        votes=votes, nf=nf,
    )
    if short_rc is not None:
        return short_rc

    return nf._finalize_closure_summary(
        args=args, agents=agents, run_agents=run_agents, initial_agent_source=initial_source,
        participating_agents=participating_agents, profile_floor_decision=profile_floor,
        deterministic_plan=det_plan, route_payload=route_payload, override_history=override_history,
        prediction_history=prediction_history, timeline=timeline, rounds=rounds, stop_loss=stop_loss,
        votes=votes, script_start=script_start, out_dir=out_dir, b_route_active=b_route_active,
    )


def bind_round_helpers(nf: Any) -> dict[str, Any]:
    return {
        "_execute_needs_fix_fast_under_recovery": _bind(_execute_needs_fix_fast_under_recovery, nf),
    }
