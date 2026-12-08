"""Execute the selected Chapter 6 orchestration under the acquired gate."""

from __future__ import annotations

import _run_single_task_chapter6_lane_lane_step as _lane_step
from typing import Any


def _execute_under_gate(m, args, task_id, out_dir, profile_policy, gate_handle, gate_result, handoff,
                        milestone_handoff_payload):
    summary: dict[str, Any] = {
        "cmd": "run-single-task-chapter6",
        "task_id": task_id,
        "status": "running",
        "profile_policy": profile_policy,
        "out_dir": str(out_dir).replace("\\", "/"),
        "steps": [],
        "stop_reason": "",
        "b_route_gate": gate_result,
        "runtime_verified": False,
        "default_b_enabled": False,
        "milestone_handoff": {
            "path": str(args.milestone_handoff or ""),
            "change_plan_sha256": milestone_handoff_payload.get("change_plan_sha256"),
            "required_regressions": milestone_handoff_payload.get("required_regressions", []),
            "planned_tests": milestone_handoff_payload.get("planned_tests", []),
            "manual_obligations": milestone_handoff_payload.get("manual_obligations", []),
        } if milestone_handoff_payload else None,
    }

    result, resume_payload, initial_route, record_residual = _read_initial_state(m, out_dir, task_id, profile_policy, summary)
    if result is not None:
        return result
    prior_plan = _inspect_initial_plan(m, args, task_id, out_dir, profile_policy, gate_handle, summary,
                                       resume_payload, initial_route, milestone_handoff_payload)
    if prior_plan is not None:
        return prior_plan
    run = _lane_step.GuardedLaneSteps(
        m, task_id, out_dir, profile_policy, gate_handle, handoff, summary,
        initial_route, record_residual,
    )
    result = _execute_review_path(m, run, args, resume_payload)
    if result is not None:
        return result
    return _finish_lane(m, run, args, milestone_handoff_payload)


def _read_initial_state(m, out_dir, task_id, profile_policy, summary):
    resume_step, resume_payload = m._run_json_step(out_dir, name="resume-task", cmd=m.build_resume_task_cmd(task_id))
    summary["steps"].append(resume_step)
    summary["resume"] = resume_payload
    if int(resume_step["rc"]) != 0:
        if m._is_missing_latest_run_step(resume_step):
            resume_payload = {}
            summary["resume"] = resume_payload
        else:
            summary["status"] = "fail"
            summary["stop_reason"] = "resume-task"
            m._write_json(out_dir / "summary.json", summary)
            print(f"SINGLE_TASK_CHAPTER6 status=fail task={task_id} stop=resume-task")
            return 1, None, None, None

    record_residual = str(profile_policy["record_residual"]).strip().lower() == "true"
    initial_route_step, initial_route = m._run_json_step(
        out_dir,
        name="chapter6-route-initial",
        cmd=m.build_chapter6_route_cmd(task_id, record_residual=record_residual, fix_through=str(profile_policy["fix_through"])),
    )
    summary["steps"].append(initial_route_step)
    summary["initial_route"] = initial_route
    if int(initial_route_step["rc"]) != 0:
        if m._is_missing_latest_run_step(initial_route_step):
            initial_route = m._fresh_start_route_payload()
            summary["initial_route"] = initial_route
        elif str(initial_route.get("blocked_by") or "").strip() == "b_route_defect_routing":
            reason_code = str(initial_route.get("reason_code") or "conflict")
            return_stage = str(initial_route.get("return_stage") or "5")
            summary["status"] = "blocked"
            summary["blocked_by"] = "b_route_defect_routing"
            summary["reason_code"] = reason_code
            summary["return_stage"] = return_stage
            summary["resume_ref"] = initial_route.get("resume_ref")
            summary["stop_reason"] = f"b_route_defect_routing:{reason_code}:return_stage={return_stage}"
            m._write_json(out_dir / "summary.json", summary)
            print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={summary['stop_reason']}")
            return 2, None, None, None
        else:
            summary["status"] = "fail"
            summary["stop_reason"] = "chapter6-route-initial"
            m._write_json(out_dir / "summary.json", summary)
            print(f"SINGLE_TASK_CHAPTER6 status=fail task={task_id} stop=chapter6-route-initial")
            return 1, None, None, None
    return None, resume_payload, initial_route, record_residual



def _inspect_initial_plan(m, args, task_id, out_dir, profile_policy, gate_handle, summary, resume_payload,
                          initial_route, milestone_handoff_payload):
    plan = m.build_execution_plan(
        task_id=task_id,
        godot_bin=str(args.godot_bin),
        profile_policy=profile_policy,
        initial_route=initial_route,
        post_review_route={"preferred_lane": "inspect-first"},
        final_route={"preferred_lane": "inspect-first"},
        resume_payload=resume_payload,
    )
    summary["planned_steps"] = [step["name"] for step in plan["steps"]]
    if plan["status"] == "blocked":
        summary["status"] = "blocked"
        summary["stop_reason"] = str(plan["stop_reason"])
        m._write_json(out_dir / "summary.json", summary)
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={plan['stop_reason']}")
        return 1
    if plan["status"] == "complete":
        if milestone_handoff_payload:
            evidence_path = (m._repo_root() / args.milestone_regression_summary).resolve() if args.milestone_regression_summary else None
            ok, reason = m.validate_milestone_regressions(m._repo_root(), milestone_handoff_payload, evidence_path)
            if not ok:
                summary["status"] = "blocked"
                summary["stop_reason"] = reason
                m._write_json(out_dir / "summary.json", summary)
                return 2
        if gate_handle is not None:
            m.ch6_gate.record_chapter6_gate_event(
                m._repo_root(),
                task_id=task_id,
                consumer="run_single_task_chapter6_lane",
                event_kind="reuse",
                gate_result=gate_handle.gate_result,
                out_dir=out_dir,
                extra={"stop_reason": str(plan["stop_reason"] or "continue")},
            )
        summary["status"] = "complete"
        summary["stop_reason"] = str(plan["stop_reason"] or "continue")
        summary["runtime_verified"] = False
        summary["default_b_enabled"] = False
        m._write_json(out_dir / "summary.json", summary)
        print(f"SINGLE_TASK_CHAPTER6 status=complete task={task_id} stop={summary['stop_reason']}")
        return 0
    return None



def _execute_review_path(m, run, args, resume_payload):
    decision = m.build_orchestration_decision(
        initial_route=run.initial_route,
        post_review_route={},
        final_route={},
        resume_payload=resume_payload,
    )

    if decision["initial_phase"]["action"] == "needs-fix-fast":
        return _run_fix_phase(m, run, resume_payload)
    if decision["initial_phase"]["action"] == "fork":
        if not run.required(
            "review-pipeline-fork",
            m.build_review_pipeline_fork_cmd(run.task_id, profile_policy=run.profile_policy, godot_bin=str(args.godot_bin), frozen_context=args.frozen_context, impact_report=args.impact_report, revision=args.revision),
        ):
            return 1
    else:
        full_path_steps = [
            ("check-tdd-plan", m.build_check_tdd_plan_cmd(run.task_id, profile_policy=run.profile_policy, coordination_signals=list(args.execution_plan_signal or []))),
            ("red-first", m.build_red_first_cmd(run.task_id, profile_policy=run.profile_policy, godot_bin=str(args.godot_bin))),
            ("green", m.build_build_tdd_cmd(run.task_id, stage="green", profile_policy=run.profile_policy)),
            ("refactor", m.build_build_tdd_cmd(run.task_id, stage="refactor", profile_policy=run.profile_policy)),
            ("review-pipeline", m.build_review_pipeline_cmd(run.task_id, profile_policy=run.profile_policy, godot_bin=str(args.godot_bin), frozen_context=args.frozen_context, impact_report=args.impact_report, revision=args.revision)),
        ]
        for name, cmd in full_path_steps:
            if not run.required(name, cmd):
                return 1
    return _run_post_review(m, run, resume_payload)


def _run_fix_phase(m, run, resume_payload):
    if not run.required("needs-fix-fast", m.build_needs_fix_fast_cmd(run.task_id, profile_policy=run.profile_policy)):
        return 1
    run.final_route = run.route("chapter6-route-post-needs-fix")
    if run.final_route is None:
        return run.route_failure_code()
    final_decision = m.build_orchestration_decision(
        initial_route=run.initial_route,
        post_review_route=run.post_review_route,
        final_route=run.final_route,
        resume_payload=resume_payload,
    )
    if final_decision["final_phase"]["action"] in {"blocked", "needs-fix-fast"}:
        run.summary["status"] = "blocked"
        run.summary["stop_reason"] = str(final_decision["final_phase"]["stop_reason"] or m._route_lane(run.final_route))
        m._write_json(run.out_dir / "summary.json", run.summary)
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task={run.task_id} stop={run.summary['stop_reason']}")
        return 1
    return None


def _run_post_review(m, run, resume_payload):
    run.post_review_route = run.route("chapter6-route-post-review")
    if run.post_review_route is None:
        return run.route_failure_code()
    post_review_decision = m.build_orchestration_decision(
        initial_route=run.initial_route,
        post_review_route=run.post_review_route,
        final_route={},
        resume_payload=resume_payload,
    )
    if post_review_decision["post_review_phase"]["action"] == "blocked":
        run.summary["status"] = "blocked"
        run.summary["stop_reason"] = str(post_review_decision["post_review_phase"]["stop_reason"] or "")
        m._write_json(run.out_dir / "summary.json", run.summary)
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task={run.task_id} stop={run.summary['stop_reason']}")
        return 1

    if post_review_decision["post_review_phase"]["action"] == "needs-fix-fast":
        return _run_fix_phase(m, run, resume_payload)
    return None


def _finish_lane(m, run, args, milestone_handoff_payload):
    if not run.required("local-hard-checks-preflight", m.build_local_hard_checks_preflight_cmd(profile_policy=run.profile_policy)):
        return 1
    if not run.required("local-hard-checks", m.build_local_hard_checks_cmd(profile_policy=run.profile_policy, godot_bin=str(args.godot_bin))):
        return 1
    inspect_step, inspect_payload = m._run_json_step(run.out_dir, name="inspect-local-hard-checks", cmd=m.build_inspect_local_hard_checks_cmd())
    run.summary["steps"].append(inspect_step)
    run.summary["inspect_local_hard_checks"] = inspect_payload
    if int(inspect_step["rc"]) != 0:
        run.summary["status"] = "fail"
        run.summary["stop_reason"] = "inspect-local-hard-checks"
        m._write_json(run.out_dir / "summary.json", run.summary)
        print(f"SINGLE_TASK_CHAPTER6 status=fail task={run.task_id} stop=inspect-local-hard-checks")
        return 1

    if milestone_handoff_payload:
        evidence_path = (m._repo_root() / args.milestone_regression_summary).resolve() if args.milestone_regression_summary else None
        ok, reason = m.validate_milestone_regressions(m._repo_root(), milestone_handoff_payload, evidence_path)
        run.summary["milestone_regression_evidence"] = str(evidence_path or "")
        if not ok:
            run.summary["status"] = "blocked"
            run.summary["stop_reason"] = reason
            m._write_json(run.out_dir / "summary.json", run.summary)
            print(f"SINGLE_TASK_CHAPTER6 status=blocked task={run.task_id} stop={reason}")
            return 2
    run.summary["status"] = "ok"
    m._write_json(run.out_dir / "summary.json", run.summary)
    print(f"SINGLE_TASK_CHAPTER6 status=ok task={run.task_id} out={str((run.out_dir / 'summary.json')).replace('\\', '/')}")
    return 0
