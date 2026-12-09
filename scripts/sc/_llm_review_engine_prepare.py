"""Resolve gate, delivery settings and review inputs."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any


def _gate_context(m, args):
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
            return None, 2
        gate_task_id = raw_arg_tid.split(".", 1)[0]
        gate_res = _ch6_gate.enforce_internal_script_gate(
            m.repo_root(),
            gate_task_id,
            consumer="sc_llm_review",
        )
        if not gate_res.get("ok"):
            print(_ch6_gate.format_gate_block_message("sc-llm-review", gate_res))
            return None, 2
        expected_b_digest = gate_res.get("input_set_digest")

    triplet = None
    if args.task_id:
        try:
            triplet = m.resolve_triplet(task_id=str(args.task_id).split(".", 1)[0])
        except Exception as exc:  # noqa: BLE001
            print(f"[sc-llm-review] ERROR: failed to resolve task: {exc}")
            return None, 2

    if args.auto_commit:
        sha = m.auto_resolve_commit_for_task(triplet.task_id if triplet else "")
        if not sha:
            print("[sc-llm-review] ERROR: failed to auto-resolve commit. Use --commit <sha>.")
            return None, 2
        args.commit = sha
    return SimpleNamespace(_ch6_gate=_ch6_gate, gate_task_id=gate_task_id, expected_b_digest=expected_b_digest, triplet=triplet), None


def session(m, args):
    gated, code = _gate_context(m, args)
    if code is not None:
        return None, code
    _ch6_gate = gated._ch6_gate
    gate_task_id = gated.gate_task_id
    expected_b_digest = gated.expected_b_digest
    triplet = gated.triplet
    codex_configs: list[str] = []
    if str(args.model_reasoning_effort or "").strip():
        codex_configs.append(f'model_reasoning_effort="{str(args.model_reasoning_effort).strip()}"')

    out_dir = m.ci_dir(f"sc-llm-review-task-{triplet.task_id}") if triplet else m.ci_dir("sc-llm-review")
    claude_agents_root = m.resolve_claude_agents_root(args.claude_agents_root)
    security_profile = m.resolve_security_profile(args.security_profile)
    requested_agents = m.resolve_agents(args.agents, str(args.semantic_gate or "skip").strip().lower())
    execution_plan = m._build_agent_execution_plan(requested_agents)
    agents = list(execution_plan["ordered_agents"])
    per_agent_overrides = m.parse_agent_timeout_overrides(args.agent_timeouts)
    total_timeout_sec = int(args.timeout_sec)
    per_agent_timeout_sec = int(args.agent_timeout_sec)
    context, status = _prompt_inputs(m, args, triplet, security_profile)
    if status is not None:
        return None, status
    return SimpleNamespace(**vars(context),
        _ch6_gate=_ch6_gate, gate_task_id=gate_task_id, expected_b_digest=expected_b_digest, triplet=triplet, codex_configs=codex_configs, out_dir=out_dir, claude_agents_root=claude_agents_root, security_profile=security_profile, requested_agents=requested_agents, execution_plan=execution_plan, agents=agents, per_agent_overrides=per_agent_overrides, total_timeout_sec=total_timeout_sec, per_agent_timeout_sec=per_agent_timeout_sec,
    ), None


def _prompt_inputs(m, args, triplet, security_profile):
    threat_model = m.resolve_threat_model(args.threat_model)
    threat_ctx = m.build_threat_model_context(threat_model)
    security_ctx = m.build_security_profile_context(security_profile)
    acceptance_ctx = ""
    acceptance_meta: dict[str, Any] | None = None
    if triplet:
        acceptance_ctx, acceptance_meta = m.build_acceptance_evidence(task_id=triplet.task_id)

    review_template = ""
    template_meta: dict[str, Any] = {"review_profile": str(args.review_profile)}
    template_path_arg = str(args.review_template or "").strip()
    if template_path_arg:
        p = m.repo_root() / template_path_arg
        if p.is_file():
            review_template = m.truncate(m.strip_emoji(m.read_text(p)), max_chars=8_000)
            template_meta["review_template_source"] = template_path_arg.replace("\\", "/")
        else:
            template_meta["review_template_source"] = None
            template_meta["review_template_error"] = f"missing:{template_path_arg}"
    elif str(args.review_profile).strip().lower() == "bmad-godot":
        p = m.repo_root() / "scripts/sc/templates/llm_review/bmad-godot-review-template.txt"
        if p.is_file():
            review_template = m.truncate(m.strip_emoji(m.read_text(p)), max_chars=8_000)
            template_meta["review_template_source"] = str(p.relative_to(m.repo_root())).replace("\\", "/")
        else:
            template_meta["review_template_source"] = None
            template_meta["review_template_error"] = "missing:built_in_bmad_godot_template"

    if str(args.semantic_gate).lower() == "require":
        acc_status = str((acceptance_meta or {}).get("acceptance_status") or "").strip().lower()
        if acc_status and acc_status != "ok":
            print("[sc-llm-review] ERROR: --semantic-gate require needs sc-acceptance-check status=ok.")
            return None, 1

    acceptance_semantic_cache: dict[str, tuple[str, dict[str, Any] | None]] = {}
    changed_paths = m.build_changed_paths(args)
    surface_focus = m.derive_surface_focus(changed_paths)
    surface_focus_prompt = m.render_surface_focus_prompt(surface_focus)
    diff_ctx = m.build_diff_context(args)
    return SimpleNamespace(
        threat_model=threat_model, threat_ctx=threat_ctx, security_ctx=security_ctx, acceptance_ctx=acceptance_ctx, acceptance_meta=acceptance_meta, review_template=review_template, template_meta=template_meta, acceptance_semantic_cache=acceptance_semantic_cache, changed_paths=changed_paths, surface_focus=surface_focus, surface_focus_prompt=surface_focus_prompt, diff_ctx=diff_ctx,
    ), None
