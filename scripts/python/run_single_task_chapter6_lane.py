#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from functools import partial as _bind_ch6
import _run_single_task_chapter6_lane_profile as _lane_profile
import _run_single_task_chapter6_lane_commands as _lane_commands
import _run_single_task_chapter6_lane_routing as _lane_routing
import _run_single_task_chapter6_lane_plan as _lane_plan
import _run_single_task_chapter6_lane_process as _lane_process
import _run_single_task_chapter6_lane_entry as _lane_entry
from _plan_mvg_runtime import _LiveModuleProxy

import _b_route_chapter6_gate as ch6_gate
from impact_analysis_handoff import validate_handoff
from milestone_incremental_handoff import validate_task_handoff, validate_milestone_regressions
from _chapter6_recovery_common import route_execution_policy

_M = _LiveModuleProxy()
_M.bind(globals())
_repo_root = _bind_ch6(_lane_profile._repo_root, _M)
_today = _bind_ch6(_lane_profile._today, _M)
_default_out_dir = _bind_ch6(_lane_profile._default_out_dir, _M)
_write_json = _bind_ch6(_lane_profile._write_json, _M)


def _load_delivery_profiles() -> dict[str, Any]:
    config_path = Path(__file__).resolve().parents[1] / "sc" / "config" / "delivery_profiles.json"
    return json.loads(config_path.read_text(encoding="utf-8"))


def resolve_profile_policy(
    delivery_profile: str | None,
    *,
    security_profile: str | None = None,
    fix_through: str | None = None,
) -> dict[str, str]:
    return _lane_profile.resolve_profile_policy(
        _M, delivery_profile, security_profile=security_profile, fix_through=fix_through,
    )


def _append_handoff_args(cmd: list[str], *, frozen_context: str = "", impact_report: str = "", revision: str = "") -> list[str]:
    return _lane_profile._append_handoff_args(
        _M, cmd, frozen_context=frozen_context, impact_report=impact_report, revision=revision,
    )


def build_resume_task_cmd(task_id: str, *, frozen_context: str = "", impact_report: str = "", revision: str = "") -> list[str]:
    return _lane_commands.build_resume_task_cmd(
        _M, task_id, frozen_context=frozen_context, impact_report=impact_report, revision=revision,
    )


def build_chapter6_route_cmd(
    task_id: str,
    *,
    record_residual: bool,
    fix_through: str = "P1",
    frozen_context: str = "",
    impact_report: str = "",
    revision: str = "",
) -> list[str]:
    return _lane_commands.build_chapter6_route_cmd(
        _M, task_id, record_residual=record_residual, fix_through=fix_through, frozen_context=frozen_context, impact_report=impact_report, revision=revision,
    )


def build_check_tdd_plan_cmd(
    task_id: str,
    *,
    profile_policy: dict[str, str],
    coordination_signals: list[str] | None = None,
) -> list[str]:
    return _lane_commands.build_check_tdd_plan_cmd(
        _M, task_id, profile_policy=profile_policy, coordination_signals=coordination_signals,
    )


def build_red_first_cmd(task_id: str, *, profile_policy: dict[str, str], godot_bin: str) -> list[str]:
    return _lane_commands.build_red_first_cmd(_M, task_id, profile_policy=profile_policy, godot_bin=godot_bin)


def build_build_tdd_cmd(task_id: str, *, stage: str, profile_policy: dict[str, str]) -> list[str]:
    return _lane_commands.build_build_tdd_cmd(_M, task_id, stage=stage, profile_policy=profile_policy)


def build_review_pipeline_cmd(task_id: str, *, profile_policy: dict[str, str], godot_bin: str, fork: bool = False, frozen_context: str = "", impact_report: str = "", revision: str = "") -> list[str]:
    return _lane_commands.build_review_pipeline_cmd(
        _M, task_id, profile_policy=profile_policy, godot_bin=godot_bin, fork=fork, frozen_context=frozen_context, impact_report=impact_report, revision=revision,
    )


def build_review_pipeline_fork_cmd(task_id: str, *, profile_policy: dict[str, str], godot_bin: str, frozen_context: str = "", impact_report: str = "", revision: str = "") -> list[str]:
    return _lane_commands.build_review_pipeline_fork_cmd(
        _M, task_id, profile_policy=profile_policy, godot_bin=godot_bin, frozen_context=frozen_context, impact_report=impact_report, revision=revision,
    )


def build_needs_fix_fast_cmd(task_id: str, *, profile_policy: dict[str, str]) -> list[str]:
    return _lane_commands.build_needs_fix_fast_cmd(_M, task_id, profile_policy=profile_policy)


def build_local_hard_checks_preflight_cmd(*, profile_policy: dict[str, str]) -> list[str]:
    return _lane_commands.build_local_hard_checks_preflight_cmd(_M, profile_policy=profile_policy)


def build_local_hard_checks_cmd(*, profile_policy: dict[str, str], godot_bin: str) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/dev_cli.py",
        "run-local-hard-checks",
        "--delivery-profile",
        str(profile_policy["delivery_profile"]),
        "--skip-project-health",
    ]
    if str(godot_bin).strip():
        cmd += ["--godot-bin", str(godot_bin)]
    return cmd


def build_inspect_local_hard_checks_cmd() -> list[str]:
    return _lane_commands.build_inspect_local_hard_checks_cmd(_M)
_route_lane = _bind_ch6(_lane_routing._route_lane, _M)
_route_run_id = _bind_ch6(_lane_routing._route_run_id, _M)
_route_latest_reason = _bind_ch6(_lane_routing._route_latest_reason, _M)
_route_blocked_by = _bind_ch6(_lane_routing._route_blocked_by, _M)
_route_execution_allowed = _bind_ch6(_lane_routing._route_execution_allowed, _M)
_route_next_action = _bind_ch6(_lane_routing._route_next_action, _M)
_route_run_type = _bind_ch6(_lane_routing._route_run_type, _M)
_route_forbidden_commands = _bind_ch6(_lane_routing._route_forbidden_commands, _M)
_initial_route_has_recovery_signal = _bind_ch6(_lane_routing._initial_route_has_recovery_signal, _M)
_evaluate_route_state = _bind_ch6(_lane_routing._evaluate_route_state, _M)
_route_stop_reason = _bind_ch6(_lane_routing._route_stop_reason, _M)
_route_is_blocking = _bind_ch6(_lane_routing._route_is_blocking, _M)
_route_requires_needs_fix = _bind_ch6(_lane_routing._route_requires_needs_fix, _M)
_stringify_cmd = _bind_ch6(_lane_routing._stringify_cmd, _M)
_command_is_forbidden = _bind_ch6(_lane_routing._command_is_forbidden, _M)
_normalize_action = _bind_ch6(_lane_routing._normalize_action, _M)
_approval_stop_reason = _bind_ch6(_lane_routing._approval_stop_reason, _M)
_no_increment_stop_reason = _bind_ch6(_lane_routing._no_increment_stop_reason, _M)


def _decide_phase(
    route_payload: dict[str, Any] | None,
    *,
    allow_needs_fix: bool,
    resume_payload: dict[str, Any] | None = None,
) -> dict[str, str]:
    return _lane_routing._decide_phase(
        _M, route_payload, allow_needs_fix=allow_needs_fix, resume_payload=resume_payload,
    )


def build_orchestration_decision(
    *,
    initial_route: dict[str, Any],
    post_review_route: dict[str, Any],
    final_route: dict[str, Any],
    resume_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _lane_routing.build_orchestration_decision(
        _M, initial_route=initial_route, post_review_route=post_review_route, final_route=final_route, resume_payload=resume_payload,
    )
_build_step = _bind_ch6(_lane_plan._build_step, _M)
_review_context_next_action = _bind_ch6(_lane_plan._review_context_next_action, _M)
_stop_plan_at_review_context_boundary = _bind_ch6(_lane_plan._stop_plan_at_review_context_boundary, _M)


def build_execution_plan(
    *,
    task_id: str,
    godot_bin: str,
    profile_policy: dict[str, str],
    initial_route: dict[str, Any],
    post_review_route: dict[str, Any],
    final_route: dict[str, Any],
    resume_payload: dict[str, Any] | None = None,
    frozen_context: str = "",
    impact_report: str = "",
    revision: str = "",
) -> dict[str, Any]:
    return _lane_plan.build_execution_plan(
        _M, task_id=task_id, godot_bin=godot_bin, profile_policy=profile_policy, initial_route=initial_route, post_review_route=post_review_route, final_route=final_route, resume_payload=resume_payload, frozen_context=frozen_context, impact_report=impact_report, revision=revision,
    )
_run_cmd = _bind_ch6(_lane_process._run_cmd, _M)
_write_step_log = _bind_ch6(_lane_process._write_step_log, _M)
_parse_json_stdout = _bind_ch6(_lane_process._parse_json_stdout, _M)
_is_missing_latest_run_step = _bind_ch6(_lane_process._is_missing_latest_run_step, _M)
_fresh_start_route_payload = _bind_ch6(_lane_process._fresh_start_route_payload, _M)
_run_json_step = _bind_ch6(_lane_process._run_json_step, _M)
_run_plain_step = _bind_ch6(_lane_process._run_plain_step, _M)


def build_parser() -> argparse.ArgumentParser:
    return _lane_entry.build_parser(_M)


def main() -> int:
    args = build_parser().parse_args()
    raw_task_id = str(args.task_id)
    if ch6_gate.STRICT_TASK_ID_RE.fullmatch(raw_task_id) is None:
        gate_blocked = ch6_gate.enforce_internal_script_gate(_repo_root(), raw_task_id, consumer="run_single_task_chapter6_lane")
        stop_reason = f"b_route_chapter6_gate:{gate_blocked.get('reason_code')}:return_stage={gate_blocked.get('return_stage')}"
        print(ch6_gate.format_gate_block_message("run_single_task_chapter6_lane", gate_blocked))
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task=invalid stop={stop_reason}")
        return 2

    task_id = raw_task_id
    out_dir = Path(str(args.out_dir).strip()) if str(args.out_dir).strip() else _default_out_dir(task_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        profile_policy = resolve_profile_policy(
            str(args.delivery_profile),
            security_profile=str(args.security_profile),
            fix_through=str(args.fix_through),
        )
    except ValueError as exc:
        payload = {
            "cmd": "run-single-task-chapter6",
            "task_id": task_id,
            "status": "fail",
            "stop_reason": "invalid_fix_through",
            "message": str(exc),
            "runtime_verified": False,
            "default_b_enabled": False,
            "steps": [],
            "out_dir": str(out_dir).replace("\\", "/"),
        }
        _write_json(out_dir / "summary.json", payload)
        print(f"SINGLE_TASK_CHAPTER6 status=fail task={task_id} stop=invalid_fix_through")
        return 2

    repo_path_root = _repo_root()
    presence = ch6_gate.detect_b_route_presence(repo_path_root, task_id)
    gate_cm = (
        ch6_gate.guarded_chapter6_execution(
            repo_path_root,
            task_id,
            consumer="run_single_task_chapter6_lane",
            out_dir=out_dir,
        )
        if presence.get("should_enforce_gate")
        else nullcontext(None)
    )
    try:
        with gate_cm as gate_handle:
            return _main_under_gate(
                args=args,
                task_id=task_id,
                out_dir=out_dir,
                profile_policy=profile_policy,
                gate_handle=gate_handle,
            )
    except ch6_gate.Chapter6GateBlockedError as exc:
        return _lane_entry._blocked_gate_summary(_M, exc, repo_path_root, task_id, out_dir, profile_policy)
_main_under_gate = _bind_ch6(_lane_entry._main_under_gate, _M)


if __name__ == "__main__":
    raise SystemExit(main())
