"""Maintain review progress and publish the existing summary."""

from __future__ import annotations

from types import SimpleNamespace


def new_progress(m, total_timeout_sec):
    diff_ctx_summary: str | None = None

    results: list[ReviewResult] = []
    hard_fail = False
    had_warnings = False
    prompt_truncated_agents: list[str] = []
    review_incomplete = False
    review_failed = False
    deadline_ts = m.time.monotonic() + total_timeout_sec
    return SimpleNamespace(hard_fail=hard_fail, had_warnings=had_warnings, prompt_truncated_agents=prompt_truncated_agents, review_incomplete=review_incomplete, review_failed=review_failed, results=results, deadline_ts=deadline_ts, diff_ctx_summary=diff_ctx_summary)


def finish(m, args, session, progress, acceptance_semantic_meta):
    summary = m.summary_base(
        mode="uncommitted" if args.uncommitted else ("commit" if args.commit else "base"),
        out_dir=session.out_dir,
        args=args,
        security_profile=session.security_profile,
        status="fail" if progress.hard_fail else ("warn" if progress.had_warnings else "ok"),
    )
    summary.update(
        {
            "base": args.base,
            "commit": args.commit,
            "task_id": session.triplet.task_id if session.triplet else None,
            "threat_model": session.threat_model,
            "template_meta": session.template_meta,
            "acceptance_meta": session.acceptance_meta,
            "acceptance_semantic_meta": acceptance_semantic_meta,
            "requested_agents": session.requested_agents,
            "execution_plan": session.execution_plan,
            "review_method": {
                "reviewer_mode": "single-reviewer",
                "required_lenses": list(m._REQUIRED_REVIEW_LENSES),
                "surface_focus": session.surface_focus,
                "changed_paths": session.changed_paths,
                "fix_through": str(getattr(args, "fix_through", "P1") or "P1"),
            },
            "completion_status": (
                "failed" if progress.review_failed
                else "incomplete" if progress.review_incomplete
                else "completed"
            ),
            "results": [r.__dict__ for r in progress.results],
            "prompt_budget": {
                "max_chars": int(args.prompt_max_chars),
                "gate": str(args.prompt_budget_gate),
                "truncated_count": len(progress.prompt_truncated_agents),
                "truncated_agents": progress.prompt_truncated_agents,
            },
        }
    )
    m.write_json(session.out_dir / "summary.json", summary)
    print(f"SC_LLM_REVIEW status={summary['status']} out={m.repo_rel(session.out_dir)}")
    return 0 if summary["completion_status"] == "completed" and summary["status"] in ("ok", "warn") else 1
