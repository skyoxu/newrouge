"""Run the existing acceptance steps and summarize their outcomes."""

from __future__ import annotations


def run(m, args, triplet, inputs):
    steps = m.run_registry_steps(
        out_dir=inputs.out_dir,
        triplet=triplet,
        args=args,
        only_steps=inputs.only_steps,
        subtasks_mode=inputs.subtasks_mode,
        security_modes=inputs.security_modes,
        needs_env_preflight=inputs.needs_env_preflight,
        godot_bin=inputs.godot_bin,
    )
    steps.extend(
        m.run_tests_bundle(
            out_dir=inputs.out_dir,
            triplet=triplet,
            only_steps=inputs.only_steps,
            has_gd_refs=inputs.has_gd_refs,
            require_headless_e2e=inputs.require_headless_e2e,
            require_executed_refs=inputs.require_executed_refs,
            audit_evidence_mode=inputs.audit_evidence_mode,
            godot_bin=inputs.godot_bin,
            run_id=inputs.run_id,
            candidate_revision=inputs.candidate_revision,
        )
    )

    if m.is_enabled(inputs.only_steps, "perf"):
        steps.append(m.step_perf_budget(inputs.out_dir, max_p95_ms=inputs.perf_p95_ms))

    if int(inputs.verification_surface_report.get("classified_count") or 0) > 0:
        surface_status = str(inputs.verification_surface_report.get("status") or "fail")
        steps.append(
            m.StepResult(
                name="verification-surface",
                status="ok" if surface_status == "ok" else "fail",
                rc=0 if surface_status == "ok" else 1,
                details=inputs.verification_surface_report,
            )
        )

    hard_failed = any(
        m.should_mark_hard_failure(step_name=s.name, status=s.status, subtasks_mode=inputs.subtasks_mode)
        for s in steps
    )
    metrics = m._collect_metrics(steps)

    risk_summary_rel: str | None = None
    if m.is_enabled(inputs.only_steps, "risk"):
        hard_failed, risk_summary_rel = m._append_risk_summary(
            out_dir=inputs.out_dir,
            triplet=triplet,
            run_id=inputs.run_id,
            hard_failed=hard_failed,
            steps=steps,
            metrics=metrics,
        )
    return _finish(m, args, triplet, inputs, steps, hard_failed, metrics, risk_summary_rel)



def _finish(m, args, triplet, inputs, steps, hard_failed, metrics, risk_summary_rel):
    summary = m._build_summary(
        mode="run",
        status="fail" if hard_failed else "ok",
        out_dir=inputs.out_dir,
        args=args,
        subtasks_mode=inputs.subtasks_mode,
        security_profile=inputs.security_profile,
        security_modes=inputs.security_modes,
        arg_errors=inputs.arg_errors,
        run_id=inputs.run_id,
        task_id=str(triplet.task_id),
        title=str(triplet.master.get("title") or ""),
        steps=steps,
        adr_refs=triplet.adr_refs(),
        chapter_refs=m._task_chapter_refs(triplet),
        test_refs=m._task_test_refs(triplet),
        task_requirements={
            "has_gd_refs": inputs.has_gd_refs,
            "requires_env_evidence_preflight": inputs.needs_env_preflight,
            "verification_surface": inputs.verification_surface_report,
        },
        metrics=metrics,
        risk_summary_rel=risk_summary_rel,
    )

    if not m._write_validated_summary(inputs.out_dir, summary):
        return 2
    m.write_markdown_report(inputs.out_dir, triplet, steps, metrics=metrics or None)
    print(f"SC_ACCEPTANCE status={summary['status']} out={inputs.out_dir}")
    return 0 if not hard_failed else 1
