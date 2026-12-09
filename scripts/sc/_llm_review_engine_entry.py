"""Orchestrate review setup and each bounded agent execution."""

from __future__ import annotations


def main(m) -> int:
    args = m.apply_delivery_profile_defaults(m.build_parser().parse_args())
    if bool(args.self_check):
        return m._run_self_check(args)
    if bool(args.dry_run_plan):
        return m._run_dry_plan(args)

    errors = m.validate_args(args)
    if errors:
        for e in errors:
            print(f"[sc-llm-review] ERROR: {e}")
        return 2

    session, exit_status = m._prepare.session(m, args)
    if exit_status is not None:
        return exit_status
    progress = m._summary.new_progress(m, session.total_timeout_sec)
    for agent in session.agents:
        outcome = m._review_agents.run(m, args, session, progress, agent)
        if outcome == 2:
            return 2
        if outcome is not None:
            acceptance_semantic_meta = outcome[0]
    return m._summary.finish(m, args, session, progress, acceptance_semantic_meta)
