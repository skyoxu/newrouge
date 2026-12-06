#!/usr/bin/env python3
"""Profile, LLM execution context, marathon diagnostics, and PipelineSession setup."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def resolve_fix_through_value(
    *, args: Any, source_execution_context: dict[str, Any] | None
) -> tuple[int | None, str]:
    requested_fix_through = str(args.fix_through or "").strip().upper()
    source_llm_context = (
        source_execution_context.get("llm_review")
        if isinstance(source_execution_context, dict) and isinstance(source_execution_context.get("llm_review"), dict)
        else {}
    )
    source_fix_through = str((source_llm_context or {}).get("fix_through") or "").strip().upper()
    if bool(args.resume or args.fork) and source_fix_through:
        if requested_fix_through and requested_fix_through != source_fix_through:
            print(
                "[sc-review-pipeline] ERROR: fix-through mismatch for resume/fork "
                f"source={source_fix_through} requested={requested_fix_through}"
            )
            return 2, ""
        fix_through = source_fix_through
    else:
        fix_through = requested_fix_through or "P1"
    if fix_through not in {"P1", "P2", "P3"}:
        print(f"[sc-review-pipeline] ERROR: invalid fix-through={fix_through}")
        return 2, ""
    args.fix_through = fix_through
    return None, fix_through


def resolve_runtime_profiles_and_floor(
    *, args: Any, source_execution_context: dict[str, Any] | None, current_git: dict[str, Any], pipe_mod: Any
) -> tuple[int | None, str, str, dict[str, Any] | None, dict[str, Any]]:
    try:
        delivery_profile, security_profile = pipe_mod._resolve_pipeline_profiles(
            requested_delivery_profile=args.delivery_profile,
            requested_security_profile=args.security_profile,
            source_execution_context=source_execution_context,
            inherit_from_source=bool(args.resume or args.abort or args.fork),
            allow_profile_reselect=bool(args.reselect_profile),
        )
    except RuntimeError as exc:
        print(f"[sc-review-pipeline] ERROR: {exc}")
        return 2, "", "", None, {}

    profile_floor_decision: dict[str, Any] | None = None
    change_scope_for_floor: dict[str, Any] = {}
    if not bool(args.resume or args.abort or args.fork):
        change_scope_for_floor = pipe_mod._derive_profile_floor_change_scope(
            source_execution_context=source_execution_context,
            current_git=current_git,
        )
        profile_floor_decision = pipe_mod._derive_delivery_profile_floor(
            delivery_profile=delivery_profile,
            security_profile=security_profile,
            change_scope=change_scope_for_floor,
            explicit_security_profile=bool(str(args.security_profile or "").strip()),
        )
        if bool(profile_floor_decision.get("applied")):
            delivery_profile = str(profile_floor_decision.get("delivery_profile") or delivery_profile)
            security_profile = str(profile_floor_decision.get("security_profile") or security_profile)
    return None, delivery_profile, security_profile, profile_floor_decision, change_scope_for_floor


def build_initial_llm_context(
    *, args: Any, out_dir: Path, task_id: str, delivery_profile: str, security_profile: str,
    change_scope_for_floor: dict[str, Any], chapter5_evidence_path: Path,
    readiness_payload: dict[str, Any], fix_through: str, pipe_mod: Any,
) -> dict[str, Any]:
    llm_defaults = pipe_mod.profile_llm_review_defaults(delivery_profile)
    try:
        triplet = pipe_mod.resolve_triplet(task_id=task_id)
    except Exception:
        triplet = None
    llm_review_plan = pipe_mod.resolve_llm_review_tier_plan(
        delivery_profile=delivery_profile, triplet=triplet, profile_defaults=llm_defaults,
    )
    raw_llm_agents = str(args.llm_agents or llm_review_plan.get("agents") or llm_defaults.get("agents") or "all")
    llm_timeout_sec = int(args.llm_timeout_sec or llm_review_plan.get("timeout_sec") or llm_defaults.get("timeout_sec") or 900)
    llm_agent_timeout_sec = int(
        args.llm_agent_timeout_sec or llm_review_plan.get("agent_timeout_sec") or llm_defaults.get("agent_timeout_sec") or 300
    )
    llm_semantic_gate = str(
        args.llm_semantic_gate or llm_review_plan.get("semantic_gate") or llm_defaults.get("semantic_gate") or "require"
    )
    llm_agents = ",".join(pipe_mod.resolve_agents(raw_llm_agents, llm_semantic_gate))
    llm_strict = bool(args.llm_strict) or bool(llm_review_plan.get("strict", False))
    llm_diff_mode = str(args.llm_diff_mode or llm_review_plan.get("diff_mode") or llm_defaults.get("diff_mode") or "full")
    llm_reviewer_subset = pipe_mod._derive_llm_reviewer_subset_from_recent_signals(
        current_out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, llm_agents=llm_agents, llm_semantic_gate=llm_semantic_gate,
        change_scope=change_scope_for_floor, explicit_llm_agents=bool(str(args.llm_agents or "").strip()),
    )
    if bool(llm_reviewer_subset.get("applied")):
        raw_list = [str(item).strip() for item in list(llm_reviewer_subset.get("agents") or []) if str(item).strip()]
        subset_agents = pipe_mod.resolve_agents(",".join(raw_list), llm_semantic_gate)
        llm_reviewer_subset = {**llm_reviewer_subset, "agents": subset_agents, "normalized_from_agents": raw_list}
        llm_agents = ",".join(subset_agents)
    llm_execution_context: dict[str, Any] = {
        **llm_review_plan, "agents": llm_agents, "timeout_sec": llm_timeout_sec,
        "agent_timeout_sec": llm_agent_timeout_sec, "semantic_gate": llm_semantic_gate,
        "strict": llm_strict, "diff_mode": llm_diff_mode, "task_id": task_id,
        "chapter5_semantic_evidence_path": str(chapter5_evidence_path).replace("\\", "/"),
        "chapter5_readiness": readiness_payload.get("readiness"), "fix_through": fix_through,
    }
    if bool(llm_reviewer_subset.get("applied")):
        llm_execution_context["derived_reviewer_subset"] = dict(llm_reviewer_subset)
    return {
        "triplet": triplet, "llm_agents": llm_agents, "llm_timeout_sec": llm_timeout_sec,
        "llm_agent_timeout_sec": llm_agent_timeout_sec, "llm_semantic_gate": llm_semantic_gate,
        "llm_strict": llm_strict, "llm_diff_mode": llm_diff_mode, "llm_execution_context": llm_execution_context,
    }


def prepare_marathon_and_capabilities(
    *, args: Any, out_dir: Path, task_id: str, run_id: str, requested_run_id: str,
    delivery_profile: str, security_profile: str, max_step_retries: int,
    summary: dict[str, Any], marathon_state: dict[str, Any] | None,
    profile_floor_decision: dict[str, Any] | None, change_scope_for_floor: dict[str, Any], pipe_mod: Any,
) -> dict[str, Any]:
    pipe_mod._prepare_env(run_id, delivery_profile, security_profile)
    pipe_mod.write_text(out_dir / "run_id.txt", run_id + "\n")
    state = marathon_state or pipe_mod.load_marathon_state(out_dir) or pipe_mod.build_initial_state(
        task_id=task_id, run_id=run_id, requested_run_id=requested_run_id,
        max_step_retries=max_step_retries, max_wall_time_sec=args.max_wall_time_sec, summary=summary,
    )
    diagnostics = state.setdefault("diagnostics", {})
    if isinstance(diagnostics, dict):
        if isinstance(profile_floor_decision, dict) and bool(profile_floor_decision.get("applied")):
            diagnostics["profile_floor"] = profile_floor_decision
        else:
            diagnostics.pop("profile_floor", None)
        profile_drift = (
            pipe_mod._detect_latest_profile_drift(
                current_out_dir=out_dir, task_id=task_id,
                delivery_profile=delivery_profile, security_profile=security_profile,
            )
            if not bool(args.resume or args.abort)
            else None
        )
        if profile_drift is not None:
            diagnostics["profile_drift"] = profile_drift
        else:
            diagnostics.pop("profile_drift", None)
        ceiling = pipe_mod._derive_change_scope_ceiling_guard(
            change_scope=change_scope_for_floor,
            profile_drift=diagnostics.get("profile_drift") if isinstance(diagnostics.get("profile_drift"), dict) else None,
        )
        if ceiling is not None:
            diagnostics["change_scope_ceiling"] = ceiling
        else:
            diagnostics.pop("change_scope_ceiling", None)
    pipe_mod.write_harness_capabilities(
        out_dir=out_dir, cmd="sc-review-pipeline", task_id=task_id, run_id=run_id,
        delivery_profile=delivery_profile, security_profile=security_profile,
    )
    return state


def apply_llm_timeout_overrides(
    *, args: Any, out_dir: Path, task_id: str, delivery_profile: str, security_profile: str,
    llm_bundle: dict[str, Any], pipe_mod: Any,
) -> tuple[dict[str, int], str]:
    requested = pipe_mod.parse_agent_timeout_overrides(getattr(args, "llm_agent_timeouts", ""))
    derived = pipe_mod.normalize_agent_timeout_overrides(
        pipe_mod._derive_llm_agent_timeout_overrides(
            current_out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
            security_profile=security_profile, llm_agents=llm_bundle["llm_agents"],
            llm_semantic_gate=llm_bundle["llm_semantic_gate"], llm_timeout_sec=llm_bundle["llm_timeout_sec"],
            llm_agent_timeout_sec=llm_bundle["llm_agent_timeout_sec"],
        )
    )
    merged = {**derived, **requested}
    llm_ctx = llm_bundle["llm_execution_context"]
    if derived:
        llm_ctx["derived_agent_timeout_overrides"] = derived
    if requested:
        llm_ctx["requested_agent_timeout_overrides"] = requested
    if merged:
        llm_ctx["agent_timeout_overrides"] = merged
    return derived, pipe_mod._format_agent_timeout_overrides(merged)


def create_turn_and_pipeline_session(
    *, args: Any, out_dir: Path, task_id: str, run_id: str, requested_run_id: str,
    delivery_profile: str, security_profile: str, max_step_retries: int,
    summary: dict[str, Any], marathon_state: dict[str, Any], llm_execution_context: dict[str, Any],
    agent_review_mode: str, script_start_monotonic: float, pipe_mod: Any,
) -> tuple[int | None, Any, str, int]:
    if args.resume:
        if str(marathon_state.get("status") or "").strip().lower() == "aborted":
            print("[sc-review-pipeline] ERROR: the selected run is aborted and cannot be resumed.")
            return 2, None, "", 0
        marathon_state = pipe_mod.resume_state(
            marathon_state, max_step_retries=max_step_retries, max_wall_time_sec=args.max_wall_time_sec
        )
    current_turn_seq = max(1, int((marathon_state or {}).get("resume_count") or 1))
    current_turn_id = pipe_mod.build_turn_id(run_id=run_id, turn_seq=current_turn_seq)
    pipe_mod.append_run_event(
        out_dir=out_dir,
        event="run_resumed" if args.resume else "run_forked" if args.fork else "run_started",
        task_id=task_id, run_id=run_id, turn_id=current_turn_id, turn_seq=current_turn_seq,
        delivery_profile=delivery_profile, security_profile=security_profile,
        status=str(summary.get("status") or "ok"),
        details={"requested_run_id": requested_run_id, "mode": "resume" if args.resume else "fork" if args.fork else "start"},
    )
    marathon_state = pipe_mod._apply_runtime_policy(
        marathon_state,
        failure_threshold=args.context_refresh_after_failures,
        resume_threshold=args.context_refresh_after_resumes,
        diff_lines_threshold=args.context_refresh_after_diff_lines,
        diff_categories_threshold=args.context_refresh_after_diff_categories,
    )
    session = pipe_mod.PipelineSession(
        args=args, out_dir=out_dir, task_id=task_id, run_id=run_id,
        turn_id=current_turn_id, turn_seq=current_turn_seq, requested_run_id=requested_run_id,
        delivery_profile=delivery_profile, security_profile=security_profile,
        llm_review_context=llm_execution_context, summary=summary, marathon_state=marathon_state,
        agent_review_mode=agent_review_mode, schema_error_log=out_dir / "summary-schema-validation-error.log",
        apply_runtime_policy=lambda st: pipe_mod._apply_runtime_policy(
            st, failure_threshold=args.context_refresh_after_failures,
            resume_threshold=args.context_refresh_after_resumes,
            diff_lines_threshold=args.context_refresh_after_diff_lines,
            diff_categories_threshold=args.context_refresh_after_diff_categories,
        ),
        apply_agent_review_signal=pipe_mod.apply_agent_review_signal,
        validate_pipeline_summary=pipe_mod.validate_pipeline_summary,
        summary_schema_error=pipe_mod.SummarySchemaError,
        write_harness_capabilities=pipe_mod.write_harness_capabilities,
        write_json=pipe_mod.write_json, write_text=pipe_mod.write_text,
        save_marathon_state=pipe_mod.save_marathon_state, build_repair_guide=pipe_mod.build_repair_guide,
        sync_soft_approval_sidecars=pipe_mod.sync_soft_approval_sidecars,
        build_execution_context=pipe_mod.build_execution_context,
        render_repair_guide_markdown=pipe_mod.render_repair_guide_markdown,
        append_run_event=pipe_mod.append_run_event, write_latest_index=pipe_mod._write_latest_index,
        write_active_task_sidecar=pipe_mod._write_active_task_sidecar,
        record_step_result=pipe_mod.record_step_result, upsert_step=pipe_mod._upsert_step,
        append_step_event=pipe_mod._append_step_event, run_step=pipe_mod._run_step,
        can_retry_failed_step=pipe_mod.can_retry_failed_step,
        step_is_already_complete=pipe_mod.step_is_already_complete,
        wall_time_exceeded=pipe_mod.wall_time_exceeded, mark_wall_time_exceeded=pipe_mod.mark_wall_time_exceeded,
        cap_step_timeout=pipe_mod.cap_step_timeout, run_agent_review_post_hook=pipe_mod._run_agent_review_post_hook,
        refresh_summary_meta=lambda cur: pipe_mod._refresh_summary_meta(cur, script_start_monotonic=script_start_monotonic),
    )
    return None, session, current_turn_id, current_turn_seq


def setup_pipeline_session_and_context(
    *, args: Any, run_ctx: dict[str, Any], task_id: str, chapter5_evidence_path: Path,
    readiness_payload: dict[str, Any], script_start_monotonic: float, pipe_mod: Any,
) -> tuple[int | None, dict[str, Any]]:
    source_execution_context = run_ctx["source_execution_context"]
    current_git = pipe_mod.current_git_fingerprint()
    prof_rc, delivery_profile, security_profile, floor_decision, floor_scope = resolve_runtime_profiles_and_floor(
        args=args, source_execution_context=source_execution_context, current_git=current_git, pipe_mod=pipe_mod,
    )
    if prof_rc is not None:
        return prof_rc, {}
    ft_rc, fix_through = resolve_fix_through_value(args=args, source_execution_context=source_execution_context)
    if ft_rc is not None:
        return ft_rc, {}
    acceptance_defaults = pipe_mod.profile_acceptance_defaults(delivery_profile)
    pipeline_defaults = pipe_mod.profile_review_pipeline_defaults(delivery_profile)
    agent_review_mode = pipe_mod._resolve_agent_review_mode(delivery_profile)
    max_step_retries = int(
        args.max_step_retries if args.max_step_retries is not None else pipeline_defaults.get("max_step_retries", 0)
    )
    out_dir = run_ctx["out_dir"]
    run_id = run_ctx["run_id"]
    llm_bundle = build_initial_llm_context(
        args=args, out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, change_scope_for_floor=floor_scope,
        chapter5_evidence_path=chapter5_evidence_path, readiness_payload=readiness_payload,
        fix_through=fix_through, pipe_mod=pipe_mod,
    )
    marathon_state = prepare_marathon_and_capabilities(
        args=args, out_dir=out_dir, task_id=task_id, run_id=run_id,
        requested_run_id=run_ctx["requested_run_id"], delivery_profile=delivery_profile,
        security_profile=security_profile, max_step_retries=max_step_retries,
        summary=run_ctx["summary"], marathon_state=run_ctx["marathon_state"],
        profile_floor_decision=floor_decision, change_scope_for_floor=floor_scope, pipe_mod=pipe_mod,
    )
    derived_timeouts, llm_agent_timeouts = apply_llm_timeout_overrides(
        args=args, out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, llm_bundle=llm_bundle, pipe_mod=pipe_mod,
    )
    sess_rc, session, turn_id, turn_seq = create_turn_and_pipeline_session(
        args=args, out_dir=out_dir, task_id=task_id, run_id=run_id,
        requested_run_id=run_ctx["requested_run_id"], delivery_profile=delivery_profile,
        security_profile=security_profile, max_step_retries=max_step_retries,
        summary=run_ctx["summary"], marathon_state=marathon_state,
        llm_execution_context=llm_bundle["llm_execution_context"],
        agent_review_mode=agent_review_mode, script_start_monotonic=script_start_monotonic, pipe_mod=pipe_mod,
    )
    if sess_rc is not None:
        return sess_rc, {}
    return None, {
        **llm_bundle, "session": session, "current_turn_id": turn_id, "current_turn_seq": turn_seq,
        "delivery_profile": delivery_profile, "security_profile": security_profile,
        "acceptance_defaults": acceptance_defaults, "derived_llm_agent_timeout_overrides": derived_timeouts,
        "llm_agent_timeouts": llm_agent_timeouts, "current_git": current_git, "fix_through": fix_through,
    }
