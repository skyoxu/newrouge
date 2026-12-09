"""Resolve review modes and build deterministic planning output."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _review_result_is_clean(m, result: ReviewResult | dict[str, Any]) -> bool:
    if isinstance(result, m.ReviewResult):
        status = str(result.status or "").strip().lower()
        rc = int(result.rc or 0)
        details = result.details if isinstance(result.details, dict) else {}
    else:
        status = str(result.get("status") or "").strip().lower()
        rc = int(result.get("rc") or 0)
        details = result.get("details") if isinstance(result.get("details"), dict) else {}
    verdict = str(details.get("verdict") or "").strip().upper()
    if status != "ok" or rc != 0:
        return False
    return verdict in {"", "OK"}


def _build_agent_execution_plan(m, agents: list[str]) -> dict[str, Any]:
    ordered_agents = [str(agent).strip() for agent in agents if str(agent).strip()]
    llm_agents = [agent for agent in ordered_agents if agent not in m.DETERMINISTIC_AGENTS]
    return {
        "ordered_agents": ordered_agents,
        "primary_agents": ordered_agents,
        "deferred_agents": [],
        "primary_llm_agents": llm_agents,
        "stages": {agent: "primary" for agent in ordered_agents},
        "semantic_deferred": False,
        "review_lenses": list(m._REQUIRED_REVIEW_LENSES),
    }


def _run_self_check(m, args: argparse.Namespace) -> int:
    out_dir = m.ci_dir("sc-llm-review-self-check")
    security_profile = m.resolve_security_profile(args.security_profile)
    errors = m.validate_args(args)
    summary = m.summary_base(mode="self-check", out_dir=out_dir, args=args, security_profile=security_profile, status="fail" if errors else "ok")
    summary["arg_validation"] = {"valid": len(errors) == 0, "errors": errors}
    m.write_json(out_dir / "summary.json", summary)
    for e in errors:
        print(f"[sc-llm-review] ERROR: {e}")
    print(f"SC_LLM_REVIEW_SELF_CHECK status={summary['status']} out={m.repo_rel(out_dir)}")
    return 0 if not errors else 2


def _run_dry_plan(m, args: argparse.Namespace) -> int:
    security_profile = m.resolve_security_profile(args.security_profile)
    errors = m.validate_args(args)
    if errors:
        for e in errors:
            print(f"[sc-llm-review] ERROR: {e}")
        return 2

    import sys
    from pathlib import Path

    python_scripts_dir = str(Path(__file__).resolve().parents[1] / "python")
    if python_scripts_dir not in sys.path:
        sys.path.insert(0, python_scripts_dir)
    import _b_route_chapter6_gate as _ch6_gate

    expected_b_digest: str | None = None
    gate_task_id: str | None = None
    if args.task_id is not None:
        import re as _re

        raw_arg_tid = str(args.task_id)
        if _re.fullmatch(r"^[1-9][0-9]*(\.[1-9][0-9]*)?$", raw_arg_tid, _re.ASCII) is None:
            print("[sc-llm-review] ERROR: --task-id must be an ASCII positive integer.")
            return 2
        gate_task_id = raw_arg_tid.split(".", 1)[0]
        gate_res = _ch6_gate.enforce_internal_script_gate(
            m.repo_root(),
            gate_task_id,
            consumer="sc_llm_review",
        )
        if not gate_res.get("ok"):
            print(_ch6_gate.format_gate_block_message("sc-llm-review", gate_res))
            return 2
        expected_b_digest = gate_res.get("input_set_digest")

    triplet = None
    if args.task_id:
        try:
            triplet = m.resolve_triplet(task_id=str(args.task_id).split(".", 1)[0])
        except Exception as exc:  # noqa: BLE001
            print(f"[sc-llm-review] ERROR: failed to resolve task: {exc}")
            return 2

    requested_agents = m.resolve_agents(args.agents, str(args.semantic_gate))
    execution_plan = m._build_agent_execution_plan(requested_agents)
    agents = list(execution_plan["ordered_agents"])
    overrides = m.parse_agent_timeout_overrides(args.agent_timeouts)
    per_agent_timeout_sec = int(args.agent_timeout_sec)
    out_dir = m.ci_dir(f"sc-llm-review-dry-plan-task-{triplet.task_id}") if triplet else m.ci_dir("sc-llm-review-dry-plan")
    plan = []
    for agent in agents:
        plan.append(
            {
                "agent": agent,
                "deterministic": agent in m.DETERMINISTIC_AGENTS,
                "timeout_sec": overrides.get(agent, per_agent_timeout_sec),
                "will_execute_llm": (not bool(args.prompts_only)) and agent not in m.DETERMINISTIC_AGENTS,
                "execution_stage": str(execution_plan["stages"].get(agent) or "primary"),
                "activation_condition": "all_prior_reviewers_clean" if agent in set(execution_plan["deferred_agents"]) else "always",
                "prompt_budget_gate": str(args.prompt_budget_gate),
                "prompt_max_chars": int(args.prompt_max_chars),
            }
        )
    summary = m.summary_base(mode="dry-run-plan", out_dir=out_dir, args=args, security_profile=security_profile, status="ok")
    summary["task_id"] = triplet.task_id if triplet else None
    summary["agents"] = agents
    summary["requested_agents"] = requested_agents
    summary["execution_plan"] = execution_plan
    summary["plan"] = plan
    m.write_json(out_dir / "summary.json", summary)
    print(f"SC_LLM_REVIEW_DRY_RUN_PLAN status={summary['status']} out={m.repo_rel(out_dir)}")
    return 0
