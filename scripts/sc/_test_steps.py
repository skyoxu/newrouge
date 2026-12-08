"""Invoke test tools or record existing skipped evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _run_self_check(m, args: argparse.Namespace) -> int:
    out_dir = m.ci_dir("sc-test-self-check")
    run_id = str(args.run_id or "").strip() or m.uuid.uuid4().hex
    task_root_id = m._normalize_task_root_id(args.task_id)
    errors: list[str] = []
    try:
        m._validate_planned_runtime_summary(
            run_id=run_id,
            args=args,
            task_root_id=task_root_id,
            include_coverage_report=not bool(args.no_coverage_report),
        )
    except m.SummarySchemaError as exc:
        errors.append(str(exc))
    payload: dict[str, Any] = {
        "cmd": "sc-test",
        "mode": "self-check",
        "status": "ok" if not errors else "fail",
        "out_dir": str(out_dir),
        "run_id": run_id,
        "type": args.type,
        "solution": args.solution,
        "configuration": args.configuration,
        "planned_steps": m._planned_steps(test_type=args.type, include_coverage_report=not bool(args.no_coverage_report), skip_smoke=bool(args.skip_smoke)),
        "arg_validation": {"valid": len(errors) == 0, "errors": errors},
    }
    if task_root_id:
        payload["task_id"] = task_root_id
    m.write_json(out_dir / "summary.json", payload)
    print(f"SC_TEST_SELF_CHECK status={payload['status']} out={out_dir}")
    return 0 if not errors else 2


def _normalize_task_root_id(m, task_id: str | None) -> str | None:
    return m._normalize_task_root_id_impl(task_id)


def _task_scoped_gdunit_refs(m, *, task_id: str | None, tests_project: Path) -> list[str]:
    return m._task_scoped_gdunit_refs_impl(task_id=task_id, tests_project=tests_project)


def _task_scoped_cs_refs(m, *, task_id: str | None) -> list[str]:
    return m._task_scoped_cs_refs_impl(task_id=task_id)


def _build_dotnet_filter_from_cs_refs(m, cs_refs: list[str]) -> str:
    return m._build_dotnet_filter_from_cs_refs_impl(cs_refs)


def run_unit(
    m,
    out_dir: Path,
    solution: str,
    configuration: str,
    *,
    run_id: str,
    task_id: str | None,
    allow_full_unit_fallback: bool,
) -> dict[str, Any]:
    return m._run_unit_impl(
        out_dir,
        solution,
        configuration,
        run_id=run_id,
        task_id=task_id,
        allow_full_unit_fallback=allow_full_unit_fallback,
    )


def run_coverage_report(m, out_dir: Path, unit_artifacts_dir: Path) -> dict[str, Any]:
    return m._run_coverage_report_impl(out_dir, unit_artifacts_dir)


def run_csharp_test_conventions(m, out_dir: Path, *, task_id: str | None) -> dict[str, Any]:
    return m._run_csharp_test_conventions_impl(out_dir, task_id=task_id)


def run_gdunit_hard(
    m,
    out_dir: Path,
    godot_bin: str,
    timeout_sec: int,
    *,
    run_id: str,
    task_id: str | None,
    require_task_scoped_refs: bool,
) -> dict[str, Any]:
    return m._run_gdunit_hard_impl(
        out_dir,
        godot_bin,
        timeout_sec,
        run_id=run_id,
        task_id=task_id,
        require_task_scoped_refs=require_task_scoped_refs,
    )


def run_smoke(m, out_dir: Path, godot_bin: str, scene: str, task_id: str | None, *, strict: bool) -> dict[str, Any]:
    return m._run_smoke_impl(out_dir, godot_bin, scene, task_id=task_id, strict=strict)


def _skipped_step(m, *, name: str, reason: str, cmd: list[str] | None) -> dict[str, Any]:
    step: dict[str, Any] = {
        "name": name,
        "status": "skipped",
        "reason": reason,
    }
    if cmd:
        step["cmd"] = list(cmd)
    return step
