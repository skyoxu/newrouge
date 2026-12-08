"""Build and validate summary, risk and self-check evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _append_risk_summary(
    m,
    *,
    out_dir: Path,
    triplet: Any,
    run_id: str,
    hard_failed: bool,
    steps: list[StepResult],
    metrics: dict[str, Any],
) -> tuple[bool, str | None]:
    try:
        risk_path, risk_payload = m.write_risk_summary(
            out_dir=out_dir,
            task_id=str(triplet.task_id),
            run_id=run_id,
            acceptance_status="fail" if hard_failed else "ok",
            steps=steps,
            metrics=metrics or None,
        )
        risk_summary_rel = str(risk_path.relative_to(m.repo_root())).replace("\\", "/")
        steps.append(
            m.StepResult(
                name="risk-summary",
                status="ok",
                rc=0,
                details={
                    "risk_summary": risk_summary_rel,
                    "levels": (risk_payload or {}).get("levels"),
                    "scores": (risk_payload or {}).get("scores"),
                    "verdict": (risk_payload or {}).get("verdict"),
                },
            )
        )
        return hard_failed, risk_summary_rel
    except Exception as exc:  # noqa: BLE001
        steps.append(m.StepResult(name="risk-summary", status="fail", rc=1, details={"error": str(exc)}))
        return True, None


def _build_summary(
    m,
    *,
    mode: str,
    status: str,
    out_dir: Path,
    args: Any,
    subtasks_mode: str,
    security_profile: str,
    security_modes: dict[str, str],
    arg_errors: list[str],
    run_id: str | None,
    task_id: str | None,
    title: str | None,
    steps: list[StepResult] | None,
    adr_refs: list[str] | None,
    chapter_refs: list[str] | None,
    test_refs: list[str] | None,
    task_requirements: dict[str, Any] | None,
    metrics: dict[str, Any] | None,
    risk_summary_rel: str | None,
    step_plan: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "schema_version": "1.1.0",
        "cmd": "sc-acceptance-check",
        "mode": mode,
        "date": m.today_str(),
        "only": args.only,
        "status": status,
        "out_dir": str(out_dir),
        "subtasks_coverage_mode": subtasks_mode,
        "security_profile": m.security_profile_payload(security_profile),
        "security_modes": security_modes,
        "arg_validation": {
            "errors": arg_errors,
            "valid": len(arg_errors) == 0,
        },
    }
    if run_id is not None:
        summary["run_id"] = run_id
    if task_id is not None:
        summary["task_id"] = task_id
    if title is not None:
        summary["title"] = title
    if steps is not None:
        summary["steps"] = [s.__dict__ for s in steps]
    if adr_refs is not None:
        summary["adr_refs"] = adr_refs
    if chapter_refs is not None:
        summary["chapter_refs"] = chapter_refs
    if test_refs is not None:
        summary["test_refs"] = test_refs
    if task_requirements:
        summary["task_requirements"] = task_requirements
    if metrics:
        summary["metrics"] = metrics
    if risk_summary_rel:
        summary["risk_summary"] = risk_summary_rel
    if step_plan is not None:
        summary["step_plan"] = step_plan
    return summary


def _write_validated_summary(m, out_dir: Path, summary: dict[str, Any]) -> bool:
    schema_error_log = out_dir / "summary-schema-validation-error.log"
    try:
        m.validate_sc_acceptance_summary(summary)
    except m.SummarySchemaError as exc:
        m.write_text(schema_error_log, f"{exc}\n")
        m.write_json(out_dir / "summary.invalid.json", summary)
        print(f"[sc-acceptance-check] ERROR: summary schema validation failed. details={schema_error_log}")
        return False
    invalid_summary_path = out_dir / "summary.invalid.json"
    if schema_error_log.exists():
        schema_error_log.unlink(missing_ok=True)
    if invalid_summary_path.exists():
        invalid_summary_path.unlink(missing_ok=True)
    m.write_json(out_dir / "summary.json", summary)
    return True


def _run_self_check(m, args: Any) -> int:
    only_steps = m.parse_only_steps(args.only)
    subtasks_mode = m.normalize_subtasks_mode(args.subtasks_coverage)
    security_profile, security_modes = m.resolve_security_modes(args)
    arg_errors = m.validate_arg_conflicts(
        only_steps=only_steps,
        subtasks_mode=subtasks_mode,
        require_headless_e2e=bool(args.require_headless_e2e),
        require_executed_refs=bool(args.require_executed_refs),
        audit_evidence_mode=security_modes["audit_evidence"],
    )
    out_dir = m.ci_dir("sc-acceptance-self-check")
    summary = m._build_summary(
        mode="self-check",
        status="fail" if arg_errors else "ok",
        out_dir=out_dir,
        args=args,
        subtasks_mode=subtasks_mode,
        security_profile=security_profile,
        security_modes=security_modes,
        arg_errors=arg_errors,
    )
    if not m._write_validated_summary(out_dir, summary):
        return 2
    for err in arg_errors:
        print(f"[sc-acceptance-check] ERROR: {err}")
    print(f"SC_ACCEPTANCE_SELF_CHECK status={summary['status']} out={out_dir}")
    return 0 if not arg_errors else 2
