"""Resolve the task-based test command and validate the planned summary."""

from __future__ import annotations

from typing import Any


def resolve_test_runtime(m, *, delivery_profile: str | None, security_profile: str | None, no_coverage_gate: bool) -> dict[str, Any]:
    resolved_delivery_profile = m.resolve_delivery_profile(delivery_profile)
    resolved_security_profile = m.resolve_security_profile(
        security_profile or m.default_security_profile_for_delivery(resolved_delivery_profile)
    )
    defaults = m.profile_test_defaults(resolved_delivery_profile)
    return {
        "delivery_profile": resolved_delivery_profile,
        "security_profile": resolved_security_profile,
        "coverage_gate": bool(defaults.get("coverage_gate", True)) and not bool(no_coverage_gate),
        "coverage_lines_min": max(0, int(defaults.get("coverage_lines_min", 90) or 0)),
        "coverage_branches_min": max(0, int(defaults.get("coverage_branches_min", 85) or 0)),
        "smoke_strict": bool(defaults.get("smoke_strict", True)),
        "allow_full_unit_fallback": bool(defaults.get("allow_full_unit_fallback", False)),
    }


def build_parser(m) -> argparse.ArgumentParser:
    ap = m.argparse.ArgumentParser(description="sc-test (test shim)")
    ap.add_argument("--self-check", action="store_true", help="Validate parser/runtime wiring and summary contract without running tests.")
    ap.add_argument("--type", choices=["unit", "integration", "e2e", "all"], default="all")
    ap.add_argument("--task-id", default=None, help="Optional task id for smoke evidence file logs/ci/<date>/task-<id>.json")
    ap.add_argument("--solution", default="auto")
    ap.add_argument("--configuration", default="Debug")
    ap.add_argument("--delivery-profile", default=None, choices=m.DELIVERY_PROFILE_CHOICES, help="Delivery profile (default: env DELIVERY_PROFILE or fast-ship).")
    ap.add_argument("--security-profile", default=None, choices=["strict", "host-safe"], help="Security profile override (default derives from delivery profile).")
    ap.add_argument("--godot-bin", default=None, help="Godot mono console binary (required for e2e/all)")
    ap.add_argument("--run-id", default=None, help="Optional run identifier for evidence binding (default: auto-generate).")
    ap.add_argument("--smoke-scene", default="res://Game.Godot/Scenes/Main.tscn", help="Main scene for smoke test")
    ap.add_argument("--timeout-sec", type=int, default=600)
    ap.add_argument("--skip-smoke", action="store_true")
    ap.add_argument("--skip-csharp-test-conventions", action="store_true", help="skip csharp test naming gate (used by strict red-first preflight)")
    ap.add_argument("--no-coverage-gate", action="store_true", help="do not enforce default coverage thresholds")
    ap.add_argument("--no-coverage-report", action="store_true", help="skip HTML coverage report generation")
    ap.add_argument(
        "--allow-full-unit-fallback",
        action="store_true",
        help="when task-scoped unit coverage reports 0.0%%, retry once without the task filter",
    )
    return ap


def _planned_steps(m, *, test_type: str, include_coverage_report: bool, skip_smoke: bool) -> list[dict[str, Any]]:
    planned: list[dict[str, Any]] = []
    if test_type in ("unit", "all"):
        planned.append({"name": "unit", "status": "skipped", "reason": "planned"})
        planned.append({"name": "csharp-test-conventions", "status": "skipped", "reason": "planned"})
        if include_coverage_report:
            planned.append({"name": "coverage-report", "status": "skipped", "reason": "planned"})
    if test_type in ("integration", "e2e", "all"):
        planned.append({"name": "gdunit-hard", "status": "skipped", "reason": "planned"})
        if not skip_smoke:
            planned.append({"name": "smoke", "status": "skipped", "reason": "planned"})
    return planned


def _validate_planned_runtime_summary(m, *, run_id: str, args: argparse.Namespace, task_root_id: str | None, include_coverage_report: bool) -> None:
    summary: dict[str, Any] = {
        "cmd": "sc-test",
        "run_id": run_id,
        "type": args.type,
        "solution": args.solution,
        "configuration": args.configuration,
        "status": "fail",
        "steps": m._planned_steps(test_type=args.type, include_coverage_report=include_coverage_report, skip_smoke=bool(args.skip_smoke)),
    }
    if task_root_id:
        summary["task_id"] = task_root_id
    m.validate_sc_test_summary(summary)
