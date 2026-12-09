"""Run deterministic or governed model review agents."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any


def run(m, args, session, progress, agent):
    execution_stage = str(session.execution_plan["stages"].get(agent) or "primary")
    remaining = int(progress.deadline_ts - m.time.monotonic())
    if remaining <= 0:
        _record_timeout(m, args, session, progress, agent, execution_stage)
        return
    if agent in m.DETERMINISTIC_AGENTS:
        _record_deterministic(m, args, session, progress, agent, execution_stage)
        return
    prepared = _prepare_prompt(m, args, session, progress, agent)
    return _run_model(m, args, session, progress, prepared, agent, execution_stage, remaining)


def _record_timeout(m, args, session, progress, agent, execution_stage):
    status = "fail" if args.strict else "skipped"
    progress.review_incomplete = True
    if status == "fail":
        progress.review_failed = True
    progress.had_warnings = True
    if status == "fail":
        progress.hard_fail = True
    progress.results.append(
        m.ReviewResult(
            agent=agent,
            status=status,
            rc=124,
            details={"execution_stage": execution_stage, "note": "Skipped due to total timeout budget exhausted.", "total_timeout_sec": session.total_timeout_sec, "agent_timeout_sec": session.per_agent_overrides.get(agent, session.per_agent_timeout_sec)},
        )
    )



def _record_deterministic(m, args, session, progress, agent, execution_stage):
    det = m.build_deterministic_review(agent=agent, out_dir=session.out_dir, task_id=session.triplet.task_id if session.triplet else None)
    verdict = (det.get("details") or {}).get("verdict")
    if det.get("status") != "ok" or verdict not in {None, "OK"}:
        progress.had_warnings = True
    if det.get("status") == "fail":
        progress.hard_fail = True
    progress.results.append(
        m.ReviewResult(
            agent=agent,
            status=str(det.get("status")),
            rc=det.get("rc"),
            cmd=det.get("cmd"),
            prompt_path=det.get("prompt_path"),
            output_path=det.get("output_path"),
            details={"execution_stage": execution_stage, "claude_agents_root": str(session.claude_agents_root), "agent_prompt_source": m.agent_prompt(agent, claude_agents_root=session.claude_agents_root, skip_agent_files=bool(args.skip_agent_prompts))[1].get("agent_prompt_source"), "security_profile": m.security_profile_payload(session.security_profile), **(det.get("details") or {}), "note": "Deterministic mapping: generated from sc-acceptance-check artifacts."},
        )
    )



def _prepare_prompt(m, args, session, progress, agent):
    base_prompt, prompt_meta = m.agent_prompt(agent, claude_agents_root=session.claude_agents_root, skip_agent_files=bool(args.skip_agent_prompts))
    prompt_shape = m._prompt_shape_for_agent(
        agent,
        delivery_profile=str(getattr(args, "delivery_profile", "") or ""),
        resolved_agents=list(session.execution_plan["primary_llm_agents"]),
        semantic_gate=str(args.semantic_gate or "skip").strip().lower(),
    )
    ctx = m.build_task_context(session.triplet, mode=prompt_shape["task_context_mode"])
    acceptance_semantic_ctx = ""
    acceptance_semantic_meta: dict[str, Any] | None = None
    acceptance_semantic_profile = prompt_shape["acceptance_semantic_profile"]
    if session.triplet and acceptance_semantic_profile != "none" and not bool(args.no_acceptance_semantic):
        if acceptance_semantic_profile not in session.acceptance_semantic_cache:
            try:
                session.acceptance_semantic_cache[acceptance_semantic_profile] = m.build_acceptance_semantic_context(
                    session.triplet,
                    profile=acceptance_semantic_profile,
                )
            except Exception:  # noqa: BLE001
                session.acceptance_semantic_cache[acceptance_semantic_profile] = ("", {"status": "error", "profile": acceptance_semantic_profile})
        acceptance_semantic_ctx, acceptance_semantic_meta = session.acceptance_semantic_cache[acceptance_semantic_profile]
    task_requirements_blob = "\n".join([ctx, session.acceptance_ctx, acceptance_semantic_ctx, session.review_template])
    fix_through = str(getattr(args, "fix_through", "P1") or "P1").strip().upper()
    fix_through_prompt = (
        "## Active must-fix threshold\n"
        f"- fix-through: {fix_through}\n"
        f"- Findings at {fix_through} or higher severity are must-fix and cannot use disposition.action=defer.\n"
    )
    blocks = [base_prompt, m._REVIEW_LENSES_PROMPT]
    if session.surface_focus_prompt:
        blocks.append(session.surface_focus_prompt)
    blocks.append(fix_through_prompt)
    if session.review_template:
        blocks.append("## Structured Review Template\n" + session.review_template.strip() + "\n")
    if ctx:
        blocks.append(ctx)
    if session.threat_ctx:
        blocks.append(session.threat_ctx)
    if session.security_ctx:
        blocks.append(session.security_ctx)
    if session.acceptance_ctx:
        blocks.append(session.acceptance_ctx)
    if str(args.diff_mode or "").strip().lower() == "full" and progress.diff_ctx_summary is None:
        diff_args = m.argparse.Namespace(**vars(args))
        diff_args.diff_mode = "summary"
        progress.diff_ctx_summary = m.build_diff_context(diff_args)
    prompt, prompt_fit_meta = m._fit_prompt_context(
        blocks=blocks,
        diff_ctx=session.diff_ctx,
        diff_ctx_summary=progress.diff_ctx_summary,
        acceptance_semantic_ctx=acceptance_semantic_ctx,
        diff_position=prompt_shape["diff_position"],
        max_chars=int(args.prompt_max_chars),
        allow_drop_acceptance_semantic=False,
    )
    prompt_used, budget_meta = m.apply_prompt_budget(prompt, max_chars=int(args.prompt_max_chars))
    if bool(budget_meta.get("truncated")):
        progress.prompt_truncated_agents.append(agent)
        progress.review_incomplete = True
        progress.had_warnings = True
        progress.hard_fail = True
    return SimpleNamespace(prompt_used=prompt_used, budget_meta=budget_meta, prompt_shape=prompt_shape, prompt_fit_meta=prompt_fit_meta, prompt_meta=prompt_meta, acceptance_semantic_meta=acceptance_semantic_meta, task_requirements_blob=task_requirements_blob)



def _run_model(m, args, session, progress, prepared, agent, execution_stage, remaining):
    prompt_path = session.out_dir / f"prompt-{agent}.md"
    output_path = session.out_dir / f"review-{agent}.md"
    trace_path = session.out_dir / f"trace-{agent}.log"
    m.write_text(prompt_path, prepared.prompt_used)
    if output_path.exists():
        try:
            output_path.unlink()
        except OSError:
            pass

    if bool(args.prompts_only):
        progress.review_incomplete = True
        progress.had_warnings = True
        progress.results.append(
            m.ReviewResult(
                agent=agent,
                status="skipped",
                prompt_path=str(prompt_path.relative_to(m.repo_root())).replace("\\", "/"),
                details={"execution_stage": execution_stage, "trace": str(trace_path.relative_to(m.repo_root())).replace("\\", "/"), "claude_agents_root": str(session.claude_agents_root), "agent_prompt_source": prepared.prompt_meta.get("agent_prompt_source"), "security_profile": m.security_profile_payload(session.security_profile), "prompt_budget": prepared.budget_meta, "prompt_shape": {**prepared.prompt_shape, **prepared.prompt_fit_meta}, "acceptance_semantic_meta": prepared.acceptance_semantic_meta, "note": "--prompts-only: LLM execution skipped."},
            )
        )
        m.write_text(trace_path, "--prompts-only: LLM execution skipped.\n")
        return (prepared.acceptance_semantic_meta,)

    agent_cap = session.per_agent_overrides.get(agent, session.per_agent_timeout_sec)
    remaining_before_sec = max(0, int(remaining))
    effective_timeout = max(1, int(agent_cap))
    if session.gate_task_id is not None and session.expected_b_digest is not None:
        recheck_llm = session._ch6_gate.evaluate_chapter6_gate(
            m.repo_root(),
            session.gate_task_id,
            expected_input_set_digest=session.expected_b_digest,
            consumer="sc_llm_review:before_llm_exec",
        )
        if not recheck_llm.get("ok"):
            print(session._ch6_gate.format_gate_block_message("sc-llm-review", recheck_llm))
            return 2
    rc, trace_out, cmd = m.run_codex_exec(
        backend=str(args.llm_backend),
        prompt=prepared.prompt_used,
        output_last_message=output_path,
        timeout_sec=effective_timeout,
        codex_configs=session.codex_configs,
    )
    m.write_text(trace_path, trace_out)

    last_msg = ""
    if output_path.is_file():
        last_msg = output_path.read_text(encoding="utf-8", errors="ignore")
        m.write_text(output_path, last_msg)

    _record_review(m, args, session, progress, prepared, agent, execution_stage, rc, cmd, last_msg,
                   prompt_path, output_path, trace_path, effective_timeout, remaining_before_sec)
    return (prepared.acceptance_semantic_meta,)



def _record_review(
    m, args, session, progress, prepared, agent, execution_stage, rc, cmd, last_msg,
    prompt_path, output_path, trace_path, effective_timeout, remaining_before_sec,
):
    status = "ok" if (rc == 0 and last_msg.strip()) else ("fail" if args.strict else "skipped")
    if status != "ok":
        progress.review_incomplete = True
        progress.had_warnings = True
    if status == "fail":
        progress.review_failed = True
        progress.hard_fail = True

    semantic_gate = str(args.semantic_gate or "skip").strip().lower()
    verdict = m.parse_verdict(last_msg)
    verdict_normalization: dict[str, Any] | None = None
    if last_msg:
        normalized_msg, normalized_verdict, verdict_normalization = m.normalize_host_safe_needs_fix(
            agent=agent,
            text=last_msg,
            security_profile=session.security_profile,
            task_requirements_blob=prepared.task_requirements_blob,
        )
        if normalized_msg != last_msg:
            last_msg = normalized_msg
            m.write_text(output_path, last_msg)
        if normalized_verdict:
            verdict = normalized_verdict

    review_contract, review_contract_errors = m.parse_review_contract(
        last_msg,
        fix_through=str(getattr(args, "fix_through", "P1") or "P1"),
    )
    if review_contract_errors:
        progress.review_incomplete = True
        progress.had_warnings = True
        if bool(args.strict):
            progress.hard_fail = True
    elif isinstance(review_contract, dict):
        contract_completion = str(review_contract.get("completion_status") or "").strip()
        if contract_completion == "failed":
            progress.review_failed = True
            progress.hard_fail = True
            progress.had_warnings = True
        elif contract_completion != "completed":
            progress.review_incomplete = True
            progress.had_warnings = True
            if bool(args.strict):
                progress.hard_fail = True
    if semantic_gate == "warn" and verdict != "OK":
        progress.had_warnings = True
    if semantic_gate == "require" and verdict != "OK":
        progress.had_warnings = True
        progress.hard_fail = True

    progress.results.append(
        m.ReviewResult(
            agent=agent,
            status=status,
            rc=rc,
            cmd=cmd,
            prompt_path=str(prompt_path.relative_to(m.repo_root())).replace("\\", "/"),
            output_path=str(output_path.relative_to(m.repo_root())).replace("\\", "/"),
            details={"execution_stage": execution_stage, "trace": str(trace_path.relative_to(m.repo_root())).replace("\\", "/"), "claude_agents_root": str(session.claude_agents_root), "agent_prompt_source": prepared.prompt_meta.get("agent_prompt_source"), "security_profile": m.security_profile_payload(session.security_profile), "total_timeout_sec": session.total_timeout_sec, "agent_timeout_sec": effective_timeout, "remaining_before_sec": remaining_before_sec, "prompt_budget": prepared.budget_meta, "prompt_shape": {**prepared.prompt_shape, **prepared.prompt_fit_meta}, "acceptance_semantic_meta": prepared.acceptance_semantic_meta, "surface_focus": session.surface_focus, "verdict": verdict, "verdict_normalization": verdict_normalization, "review_contract": review_contract, "review_contract_errors": review_contract_errors, "note": "This step is best-effort. Use --strict to make it a hard gate."},
        )
    )
