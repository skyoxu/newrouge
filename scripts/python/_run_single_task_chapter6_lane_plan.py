"""Build stage and review plans for the current route."""

from __future__ import annotations

from typing import Any


def _plan_fork(m, task_id, godot_bin, profile_policy, decision, steps, record_residual,
               frozen_context, impact_report, revision):
    steps.extend(
        [
            m._build_step(
                "review-pipeline-fork",
                m.build_review_pipeline_fork_cmd(
                    task_id,
                    profile_policy=profile_policy,
                    godot_bin=godot_bin,
                    frozen_context=frozen_context,
                    impact_report=impact_report,
                    revision=revision,
                ),
            ),
            m._build_step("chapter6-route-post-review", m.build_chapter6_route_cmd(task_id, record_residual=record_residual, fix_through=str(profile_policy["fix_through"]))),
        ]
    )
    if decision["post_review_phase"]["action"] == "needs-fix-fast":
        steps.extend(
            [
                m._build_step("needs-fix-fast", m.build_needs_fix_fast_cmd(task_id, profile_policy=profile_policy)),
                m._build_step("chapter6-route-post-needs-fix", m.build_chapter6_route_cmd(task_id, record_residual=record_residual, fix_through=str(profile_policy["fix_through"]))),
            ]
        )
        if decision["final_phase"]["action"] == "blocked":
            return {
                "status": "blocked",
                "stop_reason": str(decision["final_phase"]["stop_reason"] or ""),
                "steps": steps,
            }
    elif decision["post_review_phase"]["action"] == "blocked":
        return {
            "status": "blocked",
            "stop_reason": str(decision["post_review_phase"]["stop_reason"] or ""),
            "steps": steps,
        }

    steps.extend(
        [
            m._build_step("local-hard-checks-preflight", m.build_local_hard_checks_preflight_cmd(profile_policy=profile_policy)),
            m._build_step("local-hard-checks", m.build_local_hard_checks_cmd(profile_policy=profile_policy, godot_bin=godot_bin)),
            m._build_step("inspect-local-hard-checks", m.build_inspect_local_hard_checks_cmd()),
        ]
    )
    return {
        "status": "planned",
        "stop_reason": "",
        "steps": steps,
    }



def _plan_fix(m, task_id, godot_bin, profile_policy, decision, steps, record_residual):
    steps.extend(
        [
            m._build_step("needs-fix-fast", m.build_needs_fix_fast_cmd(task_id, profile_policy=profile_policy)),
            m._build_step("chapter6-route-post-needs-fix", m.build_chapter6_route_cmd(task_id, record_residual=record_residual, fix_through=str(profile_policy["fix_through"]))),
        ]
    )
    if decision["final_phase"]["action"] == "continue":
        steps.extend(
            [
                m._build_step("local-hard-checks-preflight", m.build_local_hard_checks_preflight_cmd(profile_policy=profile_policy)),
                m._build_step("local-hard-checks", m.build_local_hard_checks_cmd(profile_policy=profile_policy, godot_bin=godot_bin)),
                m._build_step("inspect-local-hard-checks", m.build_inspect_local_hard_checks_cmd()),
            ]
        )
    return {
        "status": "planned",
        "stop_reason": "",
        "steps": steps,
    }



def _plan_full_lane(m, task_id, godot_bin, profile_policy, decision, steps, record_residual,
                    frozen_context, impact_report, revision):
    steps.extend(
        [
            m._build_step("check-tdd-plan", m.build_check_tdd_plan_cmd(task_id, profile_policy=profile_policy)),
            m._build_step("red-first", m.build_red_first_cmd(task_id, profile_policy=profile_policy, godot_bin=godot_bin)),
            m._build_step("green", m.build_build_tdd_cmd(task_id, stage="green", profile_policy=profile_policy)),
            m._build_step("refactor", m.build_build_tdd_cmd(task_id, stage="refactor", profile_policy=profile_policy)),
            m._build_step(
                "review-pipeline",
                m.build_review_pipeline_cmd(
                    task_id,
                    profile_policy=profile_policy,
                    godot_bin=godot_bin,
                    frozen_context=frozen_context,
                    impact_report=impact_report,
                    revision=revision,
                ),
            ),
            m._build_step("chapter6-route-post-review", m.build_chapter6_route_cmd(task_id, record_residual=record_residual, fix_through=str(profile_policy["fix_through"]))),
        ]
    )

    if decision["post_review_phase"]["action"] == "needs-fix-fast":
        steps.extend(
            [
                m._build_step("needs-fix-fast", m.build_needs_fix_fast_cmd(task_id, profile_policy=profile_policy)),
                m._build_step("chapter6-route-post-needs-fix", m.build_chapter6_route_cmd(task_id, record_residual=record_residual, fix_through=str(profile_policy["fix_through"]))),
            ]
        )
        if decision["final_phase"]["action"] == "blocked":
            return {
                "status": "blocked",
                "stop_reason": str(decision["final_phase"]["stop_reason"] or ""),
                "steps": steps,
            }
    else:
        if decision["post_review_phase"]["action"] == "blocked":
            return {
                "status": "blocked",
                "stop_reason": str(decision["post_review_phase"]["stop_reason"] or ""),
                "steps": steps,
            }

    steps.extend(
        [
            m._build_step("local-hard-checks-preflight", m.build_local_hard_checks_preflight_cmd(profile_policy=profile_policy)),
            m._build_step("local-hard-checks", m.build_local_hard_checks_cmd(profile_policy=profile_policy, godot_bin=godot_bin)),
            m._build_step("inspect-local-hard-checks", m.build_inspect_local_hard_checks_cmd()),
        ]
    )
    return {
        "status": "planned",
        "stop_reason": "",
        "steps": steps,
    }


def _build_step(m, name: str, cmd: list[str]) -> dict[str, Any]:
    return {"name": name, "cmd": list(cmd)}


def _review_context_next_action(m) -> str:
    return (
        "Prepare independent consumer=review decisions, frozen context and impact report "
        "for the revision being reviewed; invoke scripts/sc/run_review_pipeline.py "
        "with the task id and review handoff. See docs/workflows/knowledge-context-freeze.md."
    )


def _stop_plan_at_review_context_boundary(m, plan: dict[str, Any]) -> dict[str, Any]:
    steps = list(plan.get("steps") or [])
    for index, step in enumerate(steps):
        name = str(step.get("name") or "")
        if name not in {"review-pipeline", "review-pipeline-fork"}:
            continue
        return {
            **plan,
            "status": "blocked",
            "stop_reason": "review_context_required",
            "pending_step": name,
            "next_action": m._review_context_next_action(),
            "steps": steps[: index + 1],
        }
    return plan


def build_execution_plan(
    m,
    *,
    task_id: str,
    godot_bin: str,
    profile_policy: dict[str, str],
    initial_route: dict[str, Any],
    post_review_route: dict[str, Any],
    final_route: dict[str, Any],
    resume_payload: dict[str, Any] | None,
    frozen_context: str,
    impact_report: str,
    revision: str,
) -> dict[str, Any]:
    record_residual = str(profile_policy.get("record_residual") or "").strip().lower() == "true"
    decision = m.build_orchestration_decision(
        initial_route=initial_route,
        post_review_route=post_review_route,
        final_route=final_route,
        resume_payload=resume_payload,
    )
    steps: list[dict[str, Any]] = [
        m._build_step("resume-task", m.build_resume_task_cmd(task_id)),
        m._build_step("chapter6-route-initial", m.build_chapter6_route_cmd(task_id, record_residual=record_residual, fix_through=str(profile_policy["fix_through"]))),
    ]
    if decision["initial_phase"]["action"] == "blocked":
        return {
            "status": "blocked",
            "stop_reason": str(decision["initial_phase"]["stop_reason"] or ""),
            "steps": steps,
        }
    if decision["initial_phase"]["action"] == "complete":
        return {
            "status": "complete",
            "stop_reason": str(decision["initial_phase"]["stop_reason"] or "continue"),
            "steps": steps,
        }

    if decision["initial_phase"]["action"] == "fork":
        return _plan_fork(m, task_id, godot_bin, profile_policy, decision, steps, record_residual,
                          frozen_context, impact_report, revision)
    if decision["initial_phase"]["action"] == "needs-fix-fast":
        return _plan_fix(m, task_id, godot_bin, profile_policy, decision, steps, record_residual)
    return _plan_full_lane(m, task_id, godot_bin, profile_policy, decision, steps, record_residual,
                           frozen_context, impact_report, revision)
