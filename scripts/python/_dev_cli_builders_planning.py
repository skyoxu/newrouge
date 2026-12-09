"""Build capability and MVG planning commands and their runtime options."""

from __future__ import annotations


def enforce_paid_api_opt_in(m, backend: str | None, *, allow_paid_api: bool = False, repo_root: str | m.Path = ".") -> None:
    import os
    env_allowed = str(os.environ.get("NEWROGUE_ALLOW_PAID_API") or os.environ.get("SC_ALLOW_PAID_API") or "").strip().lower() in {"1", "true", "yes"}
    if allow_paid_api or env_allowed:
        os.environ["NEWROGUE_ALLOW_PAID_API"] = "1"
    name = str(backend or "").strip().lower()
    if not name:
        return
    opt_in_backends = {"openai-api", "gemini-api"}
    try:
        from _isolated_runner_registry import load_llm_routing
        routing = load_llm_routing(m.Path(repo_root).resolve())
        backends_cfg = routing.get("plane_a", {}).get("backends", {})
        if isinstance(backends_cfg, dict):
            for key, cfg in backends_cfg.items():
                if isinstance(cfg, dict) and cfg.get("opt_in_only") is True:
                    opt_in_backends.add(str(key).strip().lower())
    except Exception:
        pass
    if name in opt_in_backends and not (allow_paid_api or env_allowed):
        raise ValueError(f"paid API backend '{name}' is opt-in only; pass --allow-paid-api to authorize")


def _resolve_cli_plane_b_runner(m, raw_runner: str | None, repo_root: str | m.Path) -> str:
    import os
    aliases = {"auto": None, "codex": "codex", "gemini": "gemini", "codex-cli": "codex", "gemini-cli": "gemini"}
    default_codex = str(m.Path(m.__file__).resolve().with_name("codex_isolated_model_runner.py"))
    default_codex_set = {
        default_codex,
        "codex_isolated_model_runner.py",
        "scripts/python/codex_isolated_model_runner.py",
    }
    raw_str = str(raw_runner).strip() if raw_runner is not None else None
    lowered = raw_str.lower() if raw_str is not None else None
    if lowered in aliases or (
        (raw_str is None or raw_str in default_codex_set)
        and str(os.environ.get("NEWROGUE_PLANE_B_RUNNER") or "").strip()
    ):
        from _isolated_runner_registry import resolve_plane_b_runner
        target_root = m.Path(repo_root).resolve()
        tool_root = m.Path(m.__file__).resolve().parents[2]
        runner_root = target_root if (target_root / "scripts/python/codex_isolated_model_runner.py").is_file() else tool_root
        routing_env = dict(os.environ)
        if "NEWROGUE_LLM_ROUTING_PATH" not in routing_env and (target_root / "docs/workflows/llm-routing.json").is_file():
            routing_env["NEWROGUE_LLM_ROUTING_PATH"] = str((target_root / "docs/workflows/llm-routing.json").resolve())
        requested = aliases[lowered] if lowered in aliases else None
        return str(resolve_plane_b_runner(runner_root, requested, env=routing_env))
    return raw_runner if raw_runner is not None else default_codex


def _validate_max_workers_argument(args) -> None:
    """Reject out-of-range or non-generate --max-workers before any child launch."""
    value = getattr(args, "max_workers", None)
    if value is None:
        return
    if type(value) is not int or value < 1 or value > 8:
        raise ValueError("invalid_max_workers: --max-workers must be an integer in 1..8")
    if args.stage != "generate":
        raise ValueError("--max-workers is limited to the generate stage")


def build_plan_capabilities_cmd(m, args) -> list[str]:
    m._planning_stage_arguments(args)
    m._validate_max_workers_argument(args)
    # A page/launcher can invoke dev_cli by absolute path from another cwd.
    # Reuse its interpreter and locate the child next to this module.
    cmd = [m.sys.executable, str(m.Path(m.__file__).resolve().with_name("plan_capabilities.py")),
           "--repo-root", args.repo_root, args.stage]
    if args.run_id:
        cmd += ["--run-id", args.run_id]
    if args.stage == "prepare":
        cmd += ["--input-stage", getattr(args, "input_stage", "legacy")]
        if getattr(args, "planning_contract", ""):
            cmd += ["--planning-contract", args.planning_contract]
        for task_id in args.task_id:
            cmd += ["--task-id", task_id]
        if args.allow_unready_draft:
            cmd.append("--allow-unready-draft")
        cmd += ["--source-manifest", args.source_manifest, "--ledger", args.ledger, "--semantics", args.semantics]
        if args.model_batch_char_budget is not None:
            cmd += ["--model-batch-char-budget", str(args.model_batch_char_budget)]
        cmd += [
            "--candidate-retry-limit", str(args.candidate_retry_limit),
            "--review-retry-limit", str(args.review_retry_limit),
            "--candidate-budget-sec", str(args.candidate_budget_sec),
            "--synthesis-budget-sec", str(args.synthesis_budget_sec),
            "--total-budget-sec", str(args.total_budget_sec),
            "--request-limit", str(args.request_limit),
        ]
    elif args.stage in {"generate", "review", "align"}:
        if args.runner:
            cmd += ["--runner", m._resolve_cli_plane_b_runner(args.runner, args.repo_root)]
        cmd += ["--timeout-sec", str(args.timeout_sec)]
        if args.stage == "generate":
            if getattr(args, "max_new_dispatches", None) is not None:
                cmd += ["--max-new-dispatches", str(args.max_new_dispatches)]
            if getattr(args, "pause_after_sec", None) is not None:
                cmd += ["--pause-after-sec", str(args.pause_after_sec)]
            if getattr(args, "max_workers", None) is not None:
                cmd += ["--max-workers", str(args.max_workers)]
    elif args.stage == "apply":
        if args.alignment_override:
            cmd += ["--alignment-override", args.alignment_override]
        if args.confirm:
            cmd.append("--confirm")
    elif args.stage == "validate-candidate" and args.candidate:
        cmd += ["--candidate", args.candidate]
        if getattr(args, "input_stage", "legacy") == "3b":
            cmd += ["--input-stage", "3b", "--prepared-ref", args.prepared_ref]
    return m._runtime_arguments(args, cmd)


def _planning_stage_arguments(args):
    stage = getattr(args, "input_stage", "legacy")
    contract = getattr(args, "planning_contract", "")
    prepared = getattr(args, "prepared_ref", "")
    profile = getattr(args, "planning_profile", "")
    reading = args.stage in {"validate-candidate", "validate"} and bool(getattr(args, "candidate", ""))
    runtime = args.stage in {"generate", "review", "verify-selection", "status", "validate"} and not reading
    if contract and (stage != "3b" or args.stage != "prepare"):
        raise ValueError("--planning-contract requires explicit 3b prepare")
    if stage == "legacy":
        if profile or prepared:
            raise ValueError("--prepared-ref/--planning-profile require explicit 3b")
        return
    if stage != "3b":
        raise ValueError("unsupported input stage")
    if (getattr(args, "task_id", []) or getattr(args, "allow_unready_draft", False)
            or getattr(args, "capabilities", "") or getattr(args, "manifest", "")
            or getattr(args, "evidence_ref", []) or getattr(args, "run_invocation_limit", None) is not None
            or getattr(args, "model_batch_char_budget", None) is not None
            or getattr(args, "source_manifest", "logs/ci/task-generation/source-manifest.v1.json") != "logs/ci/task-generation/source-manifest.v1.json"
            or getattr(args, "ledger", "logs/ci/task-generation/source-blocks.v1.json") != "logs/ci/task-generation/source-blocks.v1.json"
            or getattr(args, "semantics", "logs/ci/task-generation/semantic-requirements.v1.json") != "logs/ci/task-generation/semantic-requirements.v1.json"):
        raise ValueError("3b rejects legacy Task/readiness/manifest/evidence gates")
    if args.stage == "prepare":
        if not contract or prepared or profile:
            raise ValueError("3b prepare requires --planning-contract only")
        return
    if reading:
        if not prepared or profile:
            raise ValueError("3b candidate validation requires prepared-ref, candidate and no execution profile")
    elif runtime:
        from _b_route_planning_runtime import PROFILES
        cmd_name = getattr(args, "cmd", "") or getattr(args, "command", "")
        if not prepared or profile not in PROFILES:
            raise ValueError("3b execution requires --prepared-ref and known --planning-profile")
        if cmd_name in {"plan-capabilities", "plan-mvg"} and PROFILES[profile][0] != (
            "capabilities" if cmd_name == "plan-capabilities" else "mvg"
        ):
            raise ValueError("3b planning profile does not match selected planner command")
    else:
        raise ValueError("3b stage is not a planning execution or inspection stage")


def _runtime_arguments(m, args, cmd):
    m.enforce_paid_api_opt_in(None, allow_paid_api=bool(getattr(args, "allow_paid_api", False)), repo_root=getattr(args, "repo_root", "."))
    if getattr(args, "allow_paid_api", False):
        cmd.append("--allow-paid-api")
    if getattr(args, "input_stage", "legacy") == "3b" and getattr(args, "planning_profile", ""):
        cmd += ["--input-stage", "3b", "--prepared-ref", args.prepared_ref,
                "--planning-profile", args.planning_profile]
    return cmd


def build_plan_mvg_cmd(m, args) -> list[str]:
    m._planning_stage_arguments(args)
    m._validate_max_workers_argument(args)
    runner = args.runner
    if runner is None:
        runner = (m._resolve_cli_plane_b_runner(None, args.repo_root)
                  if getattr(args, "input_stage", "legacy") == "3b"
                  else "scripts/python/openai_isolated_model_runner.py")
    elif runner in {"auto", "codex", "gemini", "codex-cli", "gemini-cli"}:
        runner = m._resolve_cli_plane_b_runner(runner, args.repo_root)
    if getattr(args, "candidate", "") and args.stage != "validate":
        raise ValueError("--candidate is limited to explicit 3b MVG validate")
    cmd = [m.sys.executable, str(m.Path(m.__file__).resolve().with_name("plan_mvg.py")), "--repo-root", args.repo_root, args.stage]
    if args.run_id:
        cmd += ["--run-id", args.run_id]
    if args.stage == "prepare":
        cmd += ["--input-stage", getattr(args, "input_stage", "legacy")]
        if getattr(args, "planning_contract", ""):
            cmd += ["--planning-contract", args.planning_contract]
        if getattr(args, "run_invocation_limit", None) is not None:
            cmd += ["--run-invocation-limit", str(args.run_invocation_limit)]
        if args.capabilities:
            cmd += ["--capabilities", args.capabilities]
        if args.manifest:
            cmd += ["--manifest", args.manifest]
        for task_id in args.task_id:
            cmd += ["--task-id", task_id]
        for ref in getattr(args, "evidence_ref", []):
            cmd += ["--evidence-ref", ref]
        if args.allow_unready_draft:
            cmd.append("--allow-unready-draft")
    elif args.stage == "validate":
        if getattr(args, "input_stage", "legacy") == "3b" and args.candidate:
            cmd += ["--input-stage", "3b", "--prepared-ref", args.prepared_ref, "--candidate", args.candidate]
        elif getattr(args, "candidate", ""):
            raise ValueError("legacy MVG validate does not accept --candidate")
    elif args.stage == "generate":
        if getattr(args, "input_stage", "legacy") != "3b":
            m.enforce_paid_api_opt_in(args.llm_backend, allow_paid_api=getattr(args, "allow_paid_api", False), repo_root=args.repo_root)
        cmd += ["--timeout-sec", str(args.timeout_sec), "--llm-backend", args.llm_backend]
        if getattr(args, "input_stage", "legacy") == "3b":
            cmd += ["--runner", runner]
        if getattr(args, "max_new_dispatches", None) is not None:
            cmd += ["--max-new-dispatches", str(args.max_new_dispatches)]
        if getattr(args, "pause_after_sec", None) is not None:
            cmd += ["--pause-after-sec", str(args.pause_after_sec)]
        if getattr(args, "max_workers", None) is not None:
            cmd += ["--max-workers", str(args.max_workers)]
    elif args.stage == "review":
        cmd += ["--timeout-sec", str(args.timeout_sec), "--runner", runner]
    elif args.stage == "apply" and args.confirm:
        cmd.append("--confirm")
    elif args.stage in {"audit", "reopen-plan", "reopen"}:
        names = {"audit": ("conflict_report", "conflict_report_sha256"),
            "reopen-plan": ("audit", "audit_sha256"), "reopen": ("plan", "plan_sha256")}[args.stage]
        values = [getattr(args, name, "") for name in names]
        if bool(values[0]) != bool(values[1]) or (args.stage != "audit" and not all(values)):
            raise ValueError("plan-mvg " + args.stage + " requires the exact artifact and SHA-256 pair")
        for name, value in zip(names, values):
            if value:
                cmd += ["--" + name.replace("_", "-"), value]
    elif args.stage == "rebind-handoff":
        if not args.task_id or len(args.task_id) != 1:
            raise ValueError("plan-mvg rebind-handoff requires exactly one --task-id")
        if bool(args.change_plan) != bool(args.handoff_out):
            raise ValueError("milestone rebind requires both --change-plan and --handoff-out")
        cmd += ["--task-id", args.task_id[0]]
        if args.change_plan:
            cmd += ["--change-plan", args.change_plan, "--out", args.handoff_out]
    return m._runtime_arguments(args, cmd)
