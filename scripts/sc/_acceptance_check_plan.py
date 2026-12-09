"""Write the requested dry acceptance plan."""

from __future__ import annotations


def _dry_plan(m, args, triplet, inputs):
    out_dir = m.ci_dir(f"sc-acceptance-dry-plan-task-{triplet.task_id}") if bool(args.out_per_task) else m.ci_dir("sc-acceptance-dry-plan")
    try:
        task_id_for_plan = int(triplet.task_id)
    except (TypeError, ValueError):
        task_id_for_plan = 0
    step_plan = m.build_step_plan(
        only_steps=inputs.only_steps,
        subtasks_mode=inputs.subtasks_mode,
        security_modes=inputs.security_modes,
        has_gd_refs=inputs.has_gd_refs,
        needs_env_preflight=inputs.needs_env_preflight,
        require_headless_e2e=inputs.require_headless_e2e,
        require_executed_refs=inputs.require_executed_refs,
        audit_evidence_mode=inputs.audit_evidence_mode,
        perf_p95_ms=inputs.perf_p95_ms,
        task_id=task_id_for_plan,
    )
    summary = m._build_summary(
        mode="dry-run-plan",
        status="ok",
        out_dir=out_dir,
        args=args,
        subtasks_mode=inputs.subtasks_mode,
        security_profile=inputs.security_profile,
        security_modes=inputs.security_modes,
        arg_errors=inputs.arg_errors,
        run_id=inputs.run_id,
        task_id=str(triplet.task_id),
        title=str(triplet.master.get("title") or ""),
        task_requirements={
            "has_gd_refs": inputs.has_gd_refs,
            "requires_env_evidence_preflight": inputs.needs_env_preflight,
            "verification_surface": inputs.verification_surface_report,
        },
        step_plan=step_plan,
    )
    if not m._write_validated_summary(out_dir, summary):
        return 2
    print(f"SC_ACCEPTANCE_DRY_RUN_PLAN status={summary['status']} out={out_dir}")
    return 0
