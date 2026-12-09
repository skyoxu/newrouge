"""Build Chapter 6 steps and preserve their approved command line."""

from __future__ import annotations


def build_resume_task_cmd(m, task_id: str, *, frozen_context: str, impact_report: str, revision: str) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/dev_cli.py",
        "resume-task",
        "--task-id",
        str(task_id),
        "--recommendation-only",
        "--recommendation-format",
        "json",
    ]


def build_chapter6_route_cmd(
    m,
    task_id: str,
    *,
    record_residual: bool,
    fix_through: str,
    frozen_context: str,
    impact_report: str,
    revision: str,
) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/dev_cli.py",
        "chapter6-route",
        "--task-id",
        str(task_id),
        "--recommendation-only",
        "--recommendation-format",
        "json",
    ]
    if record_residual:
        cmd.append("--record-residual")
    cmd.extend(["--fix-through", str(fix_through or "P1")])
    return cmd


def build_check_tdd_plan_cmd(
    m,
    task_id: str,
    *,
    profile_policy: dict[str, str],
    coordination_signals: list[str] | None,
) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/sc/check_tdd_execution_plan.py",
        "--task-id",
        str(task_id),
        "--tdd-stage",
        "red-first",
        "--verify",
        str(profile_policy["red_verify"]),
        "--execution-plan-policy",
        str(profile_policy["execution_plan_policy"]),
    ]
    for signal in coordination_signals or []:
        if str(signal or "").strip():
            cmd.extend(["--coordination-signal", str(signal).strip()])
    return cmd


def build_red_first_cmd(m, task_id: str, *, profile_policy: dict[str, str], godot_bin: str) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/sc/llm_generate_tests_from_acceptance_refs.py",
        "--task-id",
        str(task_id),
        "--tdd-stage",
        "red-first",
        "--verify",
        str(profile_policy["red_verify"]),
    ]
    if str(profile_policy["red_verify"]) == "auto" and str(godot_bin).strip():
        cmd += ["--godot-bin", str(godot_bin)]
    return cmd


def build_build_tdd_cmd(m, task_id: str, *, stage: str, profile_policy: dict[str, str]) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/sc/build.py",
        "tdd",
        "--task-id",
        str(task_id),
        "--stage",
        str(stage),
        "--delivery-profile",
        str(profile_policy["delivery_profile"]),
        "--security-profile",
        str(profile_policy["security_profile"]),
    ]


def build_review_pipeline_cmd(
    m,
    task_id: str,
    *,
    profile_policy: dict[str, str],
    godot_bin: str,
    fork: bool,
    frozen_context: str,
    impact_report: str,
    revision: str,
) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/sc/run_review_pipeline.py",
        "--task-id",
        str(task_id),
        "--delivery-profile",
        str(profile_policy["delivery_profile"]),
        "--security-profile",
        str(profile_policy["security_profile"]),
        "--fix-through",
        str(profile_policy["fix_through"]),
    ]
    if str(godot_bin).strip():
        cmd += ["--godot-bin", str(godot_bin)]
    if fork:
        cmd.append("--fork")
    return m._append_handoff_args(cmd, frozen_context=frozen_context, impact_report=impact_report, revision=revision)


def build_review_pipeline_fork_cmd(
    m,
    task_id: str,
    *,
    profile_policy: dict[str, str],
    godot_bin: str,
    frozen_context: str,
    impact_report: str,
    revision: str,
) -> list[str]:
    return m.build_review_pipeline_cmd(task_id, profile_policy=profile_policy, godot_bin=godot_bin, fork=True, frozen_context=frozen_context, impact_report=impact_report, revision=revision)


def build_needs_fix_fast_cmd(m, task_id: str, *, profile_policy: dict[str, str]) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/sc/llm_review_needs_fix_fast.py",
        "--task-id",
        str(task_id),
        "--delivery-profile",
        str(profile_policy["delivery_profile"]),
        "--security-profile",
        str(profile_policy["security_profile"]),
        "--fix-through",
        str(profile_policy["fix_through"]),
        "--rerun-failing-only",
        "--max-rounds",
        str(profile_policy["needs_fix_max_rounds"]),
    ]


def build_local_hard_checks_preflight_cmd(m, *, profile_policy: dict[str, str]) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/dev_cli.py",
        "run-local-hard-checks-preflight",
        "--delivery-profile",
        str(profile_policy["delivery_profile"]),
    ]


def build_inspect_local_hard_checks_cmd(m) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/dev_cli.py",
        "inspect-run",
        "--kind",
        "local-hard-checks",
        "--recommendation-only",
        "--recommendation-format",
        "json",
    ]
