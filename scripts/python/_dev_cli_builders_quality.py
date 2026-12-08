"""Build hard-check, quality, and smoke commands."""

from __future__ import annotations


def build_gate_bundle_hard_cmd(
    *,
    delivery_profile: str,
    task_files: list[str],
    out_dir: str,
    run_id: str,
) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/run_gate_bundle.py",
        "--mode",
        "hard",
        "--task-files",
        *task_files,
    ]
    if delivery_profile:
        cmd += ["--delivery-profile", delivery_profile]
    if run_id:
        cmd += ["--run-id", run_id]
    if out_dir:
        cmd += ["--out-dir", out_dir]
    return cmd


def build_legacy_ci_pipeline_cmd(
    *,
    solution: str,
    configuration: str,
    godot_bin: str,
) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/ci_pipeline.py",
        "all",
        "--solution",
        solution,
        "--configuration",
        configuration,
        "--godot-bin",
        godot_bin,
        "--build-solutions",
    ]


def build_run_dotnet_cmd(*, solution: str, configuration: str) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/run_dotnet.py",
        "--solution",
        solution,
        "--configuration",
        configuration,
    ]


def build_quality_gates_cmd(
    *,
    solution: str,
    configuration: str,
    build_solutions: bool,
    godot_bin: str,
    delivery_profile: str,
    task_files: list[str],
    out_dir: str,
    run_id: str,
    gdunit_hard: bool,
    smoke: bool,
) -> list[str]:
    cmd = [
        "py",
        "-3",
        "scripts/python/quality_gates.py",
        "all",
    ]
    if solution:
        cmd += ["--solution", solution]
    if configuration:
        cmd += ["--configuration", configuration]
    if build_solutions:
        cmd.append("--build-solutions")
    if godot_bin:
        cmd += ["--godot-bin", godot_bin]
    if delivery_profile:
        cmd += ["--delivery-profile", delivery_profile]
    for item in task_files:
        cmd += ["--task-file", item]
    if out_dir:
        cmd += ["--out-dir", out_dir]
    if run_id:
        cmd += ["--run-id", run_id]
    if gdunit_hard:
        cmd.append("--gdunit-hard")
    if smoke:
        cmd.append("--smoke")
    return cmd


def build_run_gdunit_hard_cmd(*, godot_bin: str, report_dir: str) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/run_gdunit.py",
        "--prewarm",
        "--godot-bin",
        godot_bin,
        "--project",
        "Tests.Godot",
        "--add",
        "tests/Adapters/Config",
        "--add",
        "tests/Security/Hard",
        "--timeout-sec",
        "300",
        "--rd",
        report_dir,
    ]


def build_run_gdunit_full_cmd(*, godot_bin: str) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/run_gdunit.py",
        "--prewarm",
        "--godot-bin",
        godot_bin,
        "--project",
        "Tests.Godot",
        "--add",
        "tests/Adapters",
        "--add",
        "tests/Security/Hard",
        "--add",
        "tests/Integration",
        "--add",
        "tests/UI",
        "--timeout-sec",
        "600",
        "--rd",
        "logs/e2e/dev-cli/gdunit-full",
    ]


def build_preflight_cmd(*, test_project: str, configuration: str) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/preflight.py",
        "--test-project",
        test_project,
        "--configuration",
        configuration,
    ]


def build_smoke_strict_cmd(*, godot_bin: str, timeout_sec: int) -> list[str]:
    return [
        "py",
        "-3",
        "scripts/python/smoke_headless.py",
        "--godot-bin",
        godot_bin,
        "--project-path",
        ".",
        "--scene",
        "res://Game.Godot/Scenes/Main.tscn",
        "--timeout-sec",
        str(timeout_sec),
        "--strict",
    ]
