#!/usr/bin/env python3
"""Pipeline acceptance preflight, recovery execution runner, and debt sync."""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import os
from pathlib import Path
from typing import Any

from _review_pipeline_common import TECHNICAL_DEBT_SYNC_ERROR_RC
from _review_pipeline_guards import block_on_active_rerun_guard, resolve_active_rerun_guard


def _skip_acceptance_preflight_with_reuse(
    *, session: Any, reusable_acceptance: dict[str, Any], task_id: str,
    run_id: str, delivery_profile: str, security_profile: str,
) -> int | None:
    diagnostics = session.marathon_state.setdefault("diagnostics", {})
    if isinstance(diagnostics, dict):
        diagnostics["acceptance_preflight"] = {
            "status": "skipped",
            "reason": "matching_acceptance_already_succeeded",
            "source_summary_file": str(reusable_acceptance.get("summary_file") or ""),
        }
    os.environ["SC_ACCEPTANCE_REUSE_SUMMARY"] = str(reusable_acceptance.get("summary_file") or "")
    session.append_run_event(
        out_dir=session.out_dir, event="acceptance_preflight_skipped", task_id=task_id, run_id=run_id,
        turn_id=session.turn_id, turn_seq=session.turn_seq, delivery_profile=delivery_profile,
        security_profile=security_profile, status="skipped",
        details={
            "reason": "matching_acceptance_already_succeeded",
            "summary_file": str(reusable_acceptance.get("summary_file") or ""),
        },
    )
    if not session.persist():
        return 2
    return None


def run_acceptance_preflight(
    *, session: Any, args: Any, task_id: str, run_id: str, delivery_profile: str,
    security_profile: str, acceptance_defaults: dict[str, Any],
    planned_acceptance_cmd: list[str] | None, git_fingerprint: dict[str, Any], pipe_mod: Any,
) -> int | None:
    os.environ.pop("SC_ACCEPTANCE_REUSE_SUMMARY", None)
    if bool(args.dry_run) or bool(args.resume) or bool(args.fork):
        return None
    if bool(args.skip_test) or bool(args.skip_acceptance):
        return None
    if planned_acceptance_cmd:
        reusable = pipe_mod._find_reusable_successful_acceptance_step(
            out_dir=session.out_dir, task_id=task_id, delivery_profile=delivery_profile,
            security_profile=security_profile, planned_cmd=planned_acceptance_cmd, git_fingerprint=git_fingerprint,
        )
        if reusable is not None:
            return _skip_acceptance_preflight_with_reuse(
                session=session, reusable_acceptance=reusable, task_id=task_id,
                run_id=run_id, delivery_profile=delivery_profile, security_profile=security_profile,
            )
    cmd = pipe_mod.build_acceptance_command(
        args=args, task_id=task_id, run_id=run_id, delivery_profile=delivery_profile,
        security_profile=security_profile, acceptance_defaults=acceptance_defaults, preflight=True,
    )
    preflight_step = session.run_step(
        out_dir=session.out_dir, name="sc-acceptance-preflight", cmd=cmd, timeout_sec=600,
    )
    if preflight_step.get("status") == "ok":
        os.environ["SC_ACCEPTANCE_REUSE_SUMMARY"] = str(preflight_step.get("summary_file") or "")
        session.append_run_event(
            out_dir=session.out_dir, event="acceptance_preflight_completed", task_id=task_id, run_id=run_id,
            turn_id=session.turn_id, turn_seq=session.turn_seq, delivery_profile=delivery_profile,
            security_profile=security_profile, status="ok",
            details={
                "rc": preflight_step.get("rc"), "log": preflight_step.get("log"),
                "summary_file": preflight_step.get("summary_file"),
                "reported_out_dir": preflight_step.get("reported_out_dir"),
            },
        )
        return None
    preflight_step["name"] = "sc-acceptance-check"
    if not session.add_step(preflight_step) and session.schema_error_log.exists():
        return 2
    return session.finish()


def _try_full_or_deterministic_reuse(
    *, args: Any, session: Any, out_dir: Path, task_id: str, delivery_profile: str,
    security_profile: str, steps: list[Any], current_git: dict[str, Any],
    force_full_rerun: bool, pipe_mod: Any,
) -> int | None:
    if force_full_rerun or bool(args.resume or args.fork or args.dry_run or args.skip_test or args.skip_acceptance):
        return None
    if not bool(args.skip_llm_review):
        reusable_full = pipe_mod._find_reusable_clean_pipeline_steps(
            out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
            security_profile=security_profile, planned_steps=steps, git_fingerprint=current_git,
        )
        if reusable_full:
            pipe_mod._set_reuse_mode(session.summary, "full-clean-reuse")
            diagnostics = session.marathon_state.setdefault("diagnostics", {})
            if isinstance(diagnostics, dict):
                diagnostics["reuse_decision"] = {
                    "mode": "full-clean-reuse", "blocked": False,
                    "source_summary_file": str(reusable_full[0].get("summary_file") or ""),
                }
            for step in reusable_full:
                if not session.add_step(step):
                    return 2
            print(f"SC_REVIEW_PIPELINE status={session.summary['status']} out={out_dir}")
            return session.finish()
    reusable_det = pipe_mod._find_reusable_deterministic_steps_from_llm_only_failure(
        out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, planned_steps=steps, git_fingerprint=current_git,
    )
    if reusable_det:
        pipe_mod._set_reuse_mode(session.summary, "deterministic-only-reuse")
        diagnostics = session.marathon_state.setdefault("diagnostics", {})
        if isinstance(diagnostics, dict):
            diagnostics["reuse_decision"] = {
                "mode": "deterministic-only-reuse", "blocked": False,
                "source_summary_file": str(reusable_det[0].get("summary_file") or ""),
            }
        for step in reusable_det:
            if not session.add_step(step):
                return 2
    return None


def _try_sc_test_step_reuse(
    *, args: Any, session: Any, out_dir: Path, task_id: str, delivery_profile: str,
    security_profile: str, steps: list[Any], current_git: dict[str, Any],
    force_full_rerun: bool, pipe_mod: Any,
) -> tuple[int | None, dict[str, Any] | None]:
    existing_step_names = {
        str(step.get("name") or "").strip()
        for step in (session.summary.get("steps") if isinstance(session.summary.get("steps"), list) else [])
        if isinstance(step, dict)
    }
    if force_full_rerun or bool(args.resume or args.fork or args.dry_run or args.skip_test) or "sc-test" in existing_step_names:
        os.environ.pop("SC_TEST_REUSE_SUMMARY", None)
        return None, None
    reused = pipe_mod._find_reusable_sc_test_step(
        out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, planned_cmd=list(steps[0][1]), git_fingerprint=current_git,
    )
    if reused is None:
        return None, None
    os.environ["SC_TEST_REUSE_SUMMARY"] = str(reused.get("summary_file") or "")
    pipe_mod._set_reuse_mode(session.summary, "sc-test-reuse")
    diagnostics = session.marathon_state.setdefault("diagnostics", {})
    if isinstance(diagnostics, dict):
        diagnostics["reuse_decision"] = {
            "mode": "sc-test-reuse", "blocked": False,
            "source_summary_file": str(reused.get("summary_file") or ""),
        }
    if not session.add_step(reused):
        return 2, reused
    return None, reused


def _run_initial_pipeline_preflights(
    *, args: Any, session: Any, out_dir: Path, task_id: str, steps: list[Any],
    reused_sc_test_step: dict[str, Any] | None, pipe_mod: Any,
) -> int | None:
    if bool(args.dry_run or args.resume or args.fork):
        return None
    review_preflight_failed = pipe_mod.run_review_prerequisite_check(out_dir=out_dir, task_id=task_id)
    if review_preflight_failed is not None:
        if not session.add_step(review_preflight_failed):
            return 2 if session.schema_error_log.exists() else 1
        print(f"SC_REVIEW_PIPELINE status={session.summary['status']} out={out_dir}")
        return session.finish()
    for step_name, cmd, _timeout_sec, skipped in steps:
        if skipped or (step_name == "sc-test" and reused_sc_test_step is not None):
            continue
        preflight_failed = pipe_mod._run_cli_capability_preflight(out_dir=out_dir, step_name=step_name, cmd=cmd)
        if preflight_failed is not None:
            if not session.add_step(preflight_failed):
                return 2 if session.schema_error_log.exists() else 1
            print(f"SC_REVIEW_PIPELINE status={session.summary['status']} out={out_dir}")
            return session.finish()
    return None


def _sync_technical_debt_or_fail(
    *, session: Any, out_dir: Path, task_id: str, run_id: str,
    delivery_profile: str, fix_through: str, final_rc: int, pipe_mod: Any,
) -> int:
    try:
        pipe_mod.write_low_priority_debt_artifacts(
            out_dir=out_dir, summary=session.summary, task_id=task_id,
            run_id=run_id, delivery_profile=delivery_profile, fix_through=fix_through,
        )
    except Exception as exc:
        pipe_mod.write_text(
            out_dir / "technical-debt-sync.log",
            f"technical debt sync failed: {exc}\n"
            "Recovery: repair the register/write condition and rerun the debt sync; "
            "do not reinterpret the existing Review verdict.\n",
        )
        print(f"[sc-review-pipeline] ERROR: technical debt sync failed: {exc}")
        print(f"SC_REVIEW_PIPELINE status=fail task={task_id} stop=technical-debt-sync out={out_dir}")
        return TECHNICAL_DEBT_SYNC_ERROR_RC
    print(f"SC_REVIEW_PIPELINE status={session.summary['status']} out={out_dir}")
    return final_rc


def _apply_rerun_guard_and_timeout_memory(
    *, args: argparse.Namespace, session: Any, out_dir: Path, task_id: str, run_id: str,
    current_turn_id: str, current_turn_seq: int, delivery_profile: str, security_profile: str,
    llm_agents: str, llm_semantic_gate: str, derived_llm_agent_timeout_overrides: dict[str, Any],
    current_git: dict[str, Any], pipe_mod: Any,
) -> tuple[int | None, bool]:
    force_full_rerun = False
    skip_deterministic = bool(args.skip_test and args.skip_acceptance and not args.skip_llm_review)
    diagnostics = session.marathon_state.setdefault("diagnostics", {})
    if not bool(args.resume or args.fork or args.dry_run or args.skip_llm_review) and isinstance(diagnostics, dict):
        active_guard, force_full_rerun = resolve_active_rerun_guard(
            args=args, diagnostics=diagnostics, out_dir=out_dir, task_id=task_id,
            delivery_profile=delivery_profile, security_profile=security_profile,
            current_git=current_git, skip_deterministic=skip_deterministic, pipe_mod=pipe_mod,
        )
        if isinstance(active_guard, dict) and bool(active_guard.get("blocked")):
            return block_on_active_rerun_guard(
                session=session, active_guard=active_guard, out_dir=out_dir, task_id=task_id, run_id=run_id,
                current_turn_id=current_turn_id, current_turn_seq=current_turn_seq,
                delivery_profile=delivery_profile, security_profile=security_profile, pipe_mod=pipe_mod,
            ), force_full_rerun
    if isinstance(diagnostics, dict):
        if derived_llm_agent_timeout_overrides:
            diagnostics["llm_timeout_memory"] = {
                "overrides": dict(derived_llm_agent_timeout_overrides),
                "planned_agents": pipe_mod.resolve_agents(llm_agents, llm_semantic_gate),
            }
        else:
            diagnostics.pop("llm_timeout_memory", None)
    return None, force_full_rerun


def execute_review_pipeline_under_recovery(
    *, args: argparse.Namespace, session: Any, out_dir: Path, task_id: str, run_id: str,
    current_turn_id: str, current_turn_seq: int, delivery_profile: str, security_profile: str,
    acceptance_defaults: dict[str, Any], triplet: Any, llm_agents: str, llm_timeout_sec: int,
    llm_agent_timeout_sec: int, llm_agent_timeouts: str, llm_semantic_gate: str, llm_strict: bool,
    llm_diff_mode: str, derived_llm_agent_timeout_overrides: dict[str, Any],
    current_git: dict[str, Any], fix_through: str, rec_handle: Any, pipe_mod: Any,
) -> int:
    steps = pipe_mod.build_pipeline_steps(
        args=args, task_id=task_id, run_id=run_id, delivery_profile=delivery_profile,
        security_profile=security_profile, acceptance_defaults=acceptance_defaults, triplet=triplet,
        llm_agents=llm_agents, llm_timeout_sec=llm_timeout_sec, llm_agent_timeout_sec=llm_agent_timeout_sec,
        llm_agent_timeouts=llm_agent_timeouts, llm_semantic_gate=llm_semantic_gate,
        llm_strict=llm_strict, llm_diff_mode=llm_diff_mode, llm_backend=getattr(args, "llm_backend", None),
    )
    guard_rc, force_full_rerun = _apply_rerun_guard_and_timeout_memory(
        args=args, session=session, out_dir=out_dir, task_id=task_id, run_id=run_id,
        current_turn_id=current_turn_id, current_turn_seq=current_turn_seq,
        delivery_profile=delivery_profile, security_profile=security_profile,
        llm_agents=llm_agents, llm_semantic_gate=llm_semantic_gate,
        derived_llm_agent_timeout_overrides=derived_llm_agent_timeout_overrides,
        current_git=current_git, pipe_mod=pipe_mod,
    )
    if guard_rc is not None:
        return guard_rc
    reuse_rc = _try_full_or_deterministic_reuse(
        args=args, session=session, out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, steps=steps, current_git=current_git,
        force_full_rerun=force_full_rerun, pipe_mod=pipe_mod,
    )
    if reuse_rc is not None:
        return reuse_rc
    sc_test_rc, reused_sc_test_step = _try_sc_test_step_reuse(
        args=args, session=session, out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, steps=steps, current_git=current_git,
        force_full_rerun=force_full_rerun, pipe_mod=pipe_mod,
    )
    if sc_test_rc is not None:
        return sc_test_rc
    init_pf_rc = _run_initial_pipeline_preflights(
        args=args, session=session, out_dir=out_dir, task_id=task_id, steps=steps,
        reused_sc_test_step=reused_sc_test_step, pipe_mod=pipe_mod,
    )
    if init_pf_rc is not None:
        return init_pf_rc
    if rec_handle is not None:
        rec_handle.revalidate_boundary("before_acceptance_preflight", file_write=True)
    planned_acc_cmd = next((cmd for s_name, cmd, _t, skipped in steps if s_name == "sc-acceptance-check" and not skipped), None)
    preflight_rc = pipe_mod._run_acceptance_preflight(
        session=session, args=args, task_id=task_id, run_id=run_id, delivery_profile=delivery_profile,
        security_profile=security_profile, acceptance_defaults=acceptance_defaults,
        planned_acceptance_cmd=planned_acc_cmd, git_fingerprint=current_git,
    )
    if preflight_rc is not None:
        print(f"SC_REVIEW_PIPELINE status={session.summary['status']} out={out_dir}")
        return preflight_rc
    if rec_handle is not None:
        rec_handle.revalidate_boundary("before_execute_steps", model_invocation=not bool(args.skip_llm_review), file_write=True)
    step_rc = session.execute_steps(steps, resume_or_fork=bool(args.resume or args.fork))
    if step_rc is not None:
        return step_rc
    if rec_handle is not None:
        rec_handle.revalidate_boundary("before_finish_and_debt_sync", file_write=True)
    final_rc = session.finish()
    return _sync_technical_debt_or_fail(
        session=session, out_dir=out_dir, task_id=task_id, run_id=run_id,
        delivery_profile=delivery_profile, fix_through=fix_through, final_rc=final_rc, pipe_mod=pipe_mod,
    )


def run_with_chapter6_recovery_guard(
    *, args: Any, b_route_gate_res: dict[str, Any] | None, task_id: str,
    run_ctx: dict[str, Any], session_bundle: dict[str, Any], pipe_mod: Any,
) -> int:
    import _b_route_chapter6_recovery as _ch6_recovery

    out_dir = run_ctx["out_dir"]
    run_id = run_ctx["run_id"]
    fix_through = session_bundle["fix_through"]
    session = session_bundle["session"]
    b_route_active = bool(b_route_gate_res is not None and not b_route_gate_res.get("legacy_a_passthrough"))
    baseline_dir = out_dir if args.resume else (run_ctx["source_out_dir"] if args.fork else None)
    operation = "resume" if args.resume else ("fork" if args.fork else "implement")
    enforce_sl = not bool(args.allow_full_rerun or args.allow_repeat_deterministic_failures)
    rec_cm = (
        _ch6_recovery.guarded_chapter6_recovery(
            pipe_mod.repo_root(), task_id, run_dir=baseline_dir, out_dir=out_dir,
            operation=operation, consumer="run_review_pipeline", enforce_durable_stop_loss=enforce_sl,
        )
        if b_route_active
        else nullcontext(None)
    )
    try:
        with rec_cm as rec_handle:
            if b_route_active:
                import _b_route_defect_routing as _defect_routing

                defect_res = _defect_routing.evaluate_defect_routing(
                    pipe_mod.repo_root(), task_id, run_dir=baseline_dir,
                    recovery_result=rec_handle.recovery_result if rec_handle is not None else None,
                    fix_through=fix_through,
                )
                if not defect_res.get("local_repair_allowed"):
                    print(
                        "[sc-review-pipeline] BLOCKED by b-route-defect-routing: "
                        f"reason_code={defect_res.get('reason_code')} "
                        f"return_stage={defect_res.get('return_stage')} "
                        f"reason={defect_res.get('reason')}"
                    )
                    return 12
            if not session.persist():
                return 2
            return pipe_mod._execute_review_pipeline_under_recovery(
                args=args, session=session, out_dir=out_dir, task_id=task_id, run_id=run_id,
                current_turn_id=session_bundle["current_turn_id"], current_turn_seq=session_bundle["current_turn_seq"],
                delivery_profile=session_bundle["delivery_profile"], security_profile=session_bundle["security_profile"],
                acceptance_defaults=session_bundle["acceptance_defaults"], triplet=session_bundle["triplet"],
                llm_agents=session_bundle["llm_agents"], llm_timeout_sec=session_bundle["llm_timeout_sec"],
                llm_agent_timeout_sec=session_bundle["llm_agent_timeout_sec"],
                llm_agent_timeouts=session_bundle["llm_agent_timeouts"],
                llm_semantic_gate=session_bundle["llm_semantic_gate"], llm_strict=session_bundle["llm_strict"],
                llm_diff_mode=session_bundle["llm_diff_mode"],
                derived_llm_agent_timeout_overrides=session_bundle["derived_llm_agent_timeout_overrides"],
                current_git=session_bundle["current_git"], fix_through=fix_through, rec_handle=rec_handle,
            )
    except _ch6_recovery.Chapter6RecoveryBlockedError as exc:
        if pipe_mod._maybe_block_on_disguised_defect(
            task_id, run_dir=baseline_dir, recovery_result=exc.recovery_result, fix_through=fix_through,
        ):
            return 12
        print(_ch6_recovery.format_recovery_block_message("sc-review-pipeline", exc.recovery_result))
        return 12


def bind_runner_helpers(pipe_mod: Any) -> dict[str, Any]:
    return {
        "_run_acceptance_preflight": lambda **kw: run_acceptance_preflight(**kw, pipe_mod=pipe_mod),
        "_execute_review_pipeline_under_recovery": lambda **kw: execute_review_pipeline_under_recovery(
            **kw, pipe_mod=pipe_mod
        ),
    }
