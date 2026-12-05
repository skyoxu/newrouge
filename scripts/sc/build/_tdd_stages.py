#!/usr/bin/env python3
"""Stage execution helpers (red, green, refactor) for scripts/sc/build/tdd.py."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from _tdd_runners import print_refactor_failure_report


def fail_stage_early(
    out_dir: Path,
    summary: dict[str, Any],
    *,
    start_monotonic: float,
    before_contracts: set[str],
    allow_changes: bool,
    tdd_mod: Any,
) -> int:
    tdd_mod.write_json(out_dir / "summary.json", tdd_mod._finalize_summary(summary, start_monotonic=start_monotonic))
    print(f"SC_BUILD_TDD status=fail out={out_dir}")
    tdd_mod.assert_no_new_contract_files(before_contracts, allow_changes=allow_changes)
    return 1


def run_common_stage_preflight(
    *,
    stage: str,
    triplet: Any,
    out_dir: Path,
    summary: dict[str, Any],
    tdd_mod: Any,
) -> bool:
    preflight_step = tdd_mod.run_task_preflight(triplet=triplet, out_dir=out_dir)
    summary["steps"].append(preflight_step)
    if preflight_step["rc"] != 0:
        return False
    summary["steps"].append(tdd_mod.run_sc_analyze_task_context(task_id=triplet.task_id, out_dir=out_dir))
    ctx_step = tdd_mod.validate_task_context_required_fields(task_id=triplet.task_id, stage=stage, out_dir=out_dir)
    summary["steps"].append(ctx_step)
    return ctx_step["rc"] == 0


def execute_red_stage(
    args: argparse.Namespace,
    *,
    triplet: Any,
    resolved_solution: str,
    out_dir: Path,
    summary: dict[str, Any],
    expected_digest: str | None,
    start_monotonic: float,
    before_contracts: set[str],
    tdd_mod: Any,
) -> int:
    allow_changes = bool(args.allow_contract_changes)
    ch6_gate = tdd_mod._ch6_gate
    if not run_common_stage_preflight(stage="red", triplet=triplet, out_dir=out_dir, summary=summary, tdd_mod=tdd_mod):
        return fail_stage_early(
            out_dir, summary, start_monotonic=start_monotonic,
            before_contracts=before_contracts, allow_changes=allow_changes, tdd_mod=tdd_mod,
        )
    try:
        tdd_mod._check_b_route_tdd_gate(str(triplet.task_id), step_name="before_ensure_red_test_exists", expected_digest=expected_digest)
    except ch6_gate.Chapter6GateBlockedError as exc:
        print(ch6_gate.format_gate_block_message("sc-build-tdd", exc.gate_result))
        return 2

    test_path = tdd_mod.ensure_red_test_exists(
        triplet.task_id,
        str(triplet.master.get("title") or ""),
        allow_create=args.generate_red_test,
        out_dir=out_dir,
    )
    if not test_path:
        tdd_mod.write_json(out_dir / "summary.json", tdd_mod._finalize_summary(summary, start_monotonic=start_monotonic))
        print("[sc-build-tdd] ERROR: no task-scoped test found. Use --generate-red-test to create one.")
        return 2

    try:
        tdd_mod._check_b_route_tdd_gate(str(triplet.task_id), step_name="before_run_dotnet_test_filtered", expected_digest=expected_digest)
    except ch6_gate.Chapter6GateBlockedError as exc:
        print(ch6_gate.format_gate_block_message("sc-build-tdd", exc.gate_result))
        return 2

    step = tdd_mod.run_dotnet_test_filtered(
        triplet.task_id,
        solution=resolved_solution,
        configuration=args.configuration,
        out_dir=out_dir,
    )
    summary["steps"].append(step)
    verify_log_path = Path(str(step.get("log") or ""))
    verify_log_text = verify_log_path.read_text(encoding="utf-8", errors="ignore") if verify_log_path.is_file() else ""
    expected_refs = [*tdd_mod._collect_task_test_refs(triplet), str(test_path).replace("\\", "/")]
    red_verify = tdd_mod.evaluate_direct_dotnet_red(
        test_step=step,
        verify_log_text=verify_log_text,
        expected_test_refs=expected_refs,
    )
    summary["red_verify"] = red_verify
    summary["status"] = "ok" if red_verify["status"] == "ok" else "fail"
    tdd_mod.write_json(out_dir / "summary.json", tdd_mod._finalize_summary(summary, start_monotonic=start_monotonic))
    print(f"SC_BUILD_TDD status={summary['status']} out={out_dir}")
    tdd_mod.assert_no_new_contract_files(before_contracts, allow_changes=allow_changes)
    return 0 if summary["status"] == "ok" else 1


def execute_green_stage(
    args: argparse.Namespace,
    *,
    triplet: Any,
    runtime: dict[str, Any],
    resolved_solution: str,
    out_dir: Path,
    summary: dict[str, Any],
    expected_digest: str | None,
    start_monotonic: float,
    before_contracts: set[str],
    tdd_mod: Any,
) -> int:
    allow_changes = bool(args.allow_contract_changes)
    ch6_gate = tdd_mod._ch6_gate
    prereq_step = tdd_mod.validate_green_red_prerequisite(task_id=triplet.task_id, out_dir=out_dir, triplet=triplet)
    summary["steps"].append(prereq_step)
    if prereq_step["rc"] != 0:
        return fail_stage_early(
            out_dir, summary, start_monotonic=start_monotonic,
            before_contracts=before_contracts, allow_changes=allow_changes, tdd_mod=tdd_mod,
        )
    if not run_common_stage_preflight(stage="green", triplet=triplet, out_dir=out_dir, summary=summary, tdd_mod=tdd_mod):
        return fail_stage_early(
            out_dir, summary, start_monotonic=start_monotonic,
            before_contracts=before_contracts, allow_changes=allow_changes, tdd_mod=tdd_mod,
        )
    try:
        tdd_mod._check_b_route_tdd_gate(str(triplet.task_id), step_name="before_run_green_gate", expected_digest=expected_digest)
    except ch6_gate.Chapter6GateBlockedError as exc:
        print(ch6_gate.format_gate_block_message("sc-build-tdd", exc.gate_result))
        return 2

    step = tdd_mod.run_green_gate(
        task_id=triplet.task_id,
        triplet=triplet,
        solution=resolved_solution,
        configuration=args.configuration,
        out_dir=out_dir,
        coverage_gate=bool(runtime["coverage_gate"]),
        coverage_lines_min=int(runtime["coverage_lines_min"]),
        coverage_branches_min=int(runtime["coverage_branches_min"]),
        green_scope=args.green_scope,
    )
    summary["steps"].append(step)
    if step["rc"] == 2:
        summary["steps"].append(tdd_mod.write_coverage_hotspots(ci_out_dir=out_dir, run_dotnet_output=step.get("stdout") or ""))
    green_ok = step["rc"] == 0 and not tdd_mod._is_false_green_step(step)
    summary["status"] = "ok" if green_ok else "fail"
    tdd_mod.write_json(out_dir / "summary.json", tdd_mod._finalize_summary(summary, start_monotonic=start_monotonic))
    print(f"SC_BUILD_TDD status={summary['status']} out={out_dir}")
    tdd_mod.assert_no_new_contract_files(before_contracts, allow_changes=allow_changes)
    return 0 if green_ok else 1


def execute_refactor_stage(
    args: argparse.Namespace,
    *,
    triplet: Any,
    out_dir: Path,
    summary: dict[str, Any],
    expected_digest: str | None,
    start_monotonic: float,
    before_contracts: set[str],
    tdd_mod: Any,
) -> int:
    allow_changes = bool(args.allow_contract_changes)
    ch6_gate = tdd_mod._ch6_gate
    prereq_step = tdd_mod.validate_refactor_green_prerequisite(task_id=triplet.task_id, out_dir=out_dir)
    summary["steps"].append(prereq_step)
    if prereq_step["rc"] != 0:
        return fail_stage_early(
            out_dir, summary, start_monotonic=start_monotonic,
            before_contracts=before_contracts, allow_changes=allow_changes, tdd_mod=tdd_mod,
        )
    if not run_common_stage_preflight(stage="refactor", triplet=triplet, out_dir=out_dir, summary=summary, tdd_mod=tdd_mod):
        return fail_stage_early(
            out_dir, summary, start_monotonic=start_monotonic,
            before_contracts=before_contracts, allow_changes=allow_changes, tdd_mod=tdd_mod,
        )
    try:
        tdd_mod._check_b_route_tdd_gate(str(triplet.task_id), step_name="before_run_refactor_checks", expected_digest=expected_digest)
    except ch6_gate.Chapter6GateBlockedError as exc:
        print(ch6_gate.format_gate_block_message("sc-build-tdd", exc.gate_result))
        return 2

    steps = tdd_mod.run_refactor_checks(out_dir, task_id=triplet.task_id)
    summary["steps"].extend(steps)
    executed = [s for s in steps if str(s.get("status") or "").strip().lower() != "skipped"]
    ok = bool(executed) and all(s["rc"] == 0 for s in steps) and all(
        str(s.get("status") or "").strip().lower() != "planned" for s in steps
    )
    summary["status"] = "ok" if ok else "fail"
    tdd_mod.write_json(out_dir / "summary.json", tdd_mod._finalize_summary(summary, start_monotonic=start_monotonic))
    if summary["status"] != "ok":
        print_refactor_failure_report(out_dir, steps)
    else:
        print(f"SC_BUILD_TDD status=ok out={out_dir}")
    tdd_mod.assert_no_new_contract_files(before_contracts, allow_changes=allow_changes)
    return 0 if summary["status"] == "ok" else 1
