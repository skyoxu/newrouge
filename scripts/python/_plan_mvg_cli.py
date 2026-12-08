"""CLI argument parser, runner resolution, and legacy stage dispatcher for plan_mvg."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _resolve_cli_runner(raw_runner: str | None, root: Path, *, input_stage: str, command: str) -> str:
    aliases = {"auto": None, "codex": "codex", "gemini": "gemini", "codex-cli": "codex", "gemini-cli": "gemini"}
    default_codex = str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py"))
    default_openai = str(Path(__file__).resolve().with_name("openai_isolated_model_runner.py"))
    default_codex_set = {
        default_codex,
        "codex_isolated_model_runner.py",
        "scripts/python/codex_isolated_model_runner.py",
        str((root / "scripts/python/codex_isolated_model_runner.py").resolve()),
    }
    raw_str = str(raw_runner).strip() if raw_runner is not None else None
    lowered = raw_str.lower() if raw_str is not None else None
    if lowered in aliases or (
        input_stage == "3b"
        and (raw_str is None or raw_str in default_codex_set)
        and str(os.environ.get("NEWROGUE_PLANE_B_RUNNER") or "").strip()
    ):
        from _isolated_runner_registry import resolve_plane_b_runner

        tool_root = Path(__file__).resolve().parents[2]
        routing_env = dict(os.environ)
        if "NEWROGUE_LLM_ROUTING_PATH" not in routing_env and (root / "docs/workflows/llm-routing.json").is_file():
            routing_env["NEWROGUE_LLM_ROUTING_PATH"] = str((root / "docs/workflows/llm-routing.json").resolve())
        requested = aliases[lowered] if lowered in aliases else None
        return str(resolve_plane_b_runner(tool_root, requested, env=routing_env))
    if input_stage == "3b" and (raw_str is None or raw_str in default_codex_set):
        return default_codex
    if raw_str is None:
        return default_openai if command == "review" else default_codex
    return raw_str


def build_base_parser(*, description: str | None) -> tuple[argparse.ArgumentParser, Any]:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument(
        "--allow-paid-api",
        action="store_true",
        help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prepare = sub.add_parser("prepare")
    p_prepare.add_argument("--run-id", required=True)
    p_prepare.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p_prepare.add_argument("--planning-contract")
    p_prepare.add_argument("--capabilities", default="")
    p_prepare.add_argument("--task-id", action="append", default=[])
    p_prepare.add_argument("--manifest", default="")
    p_prepare.add_argument("--evidence-ref", action="append", default=[],
                           help="additional existing verification file to include in the immutable input")
    p_prepare.add_argument("--allow-unready-draft", action="store_true")
    p_prepare.add_argument("--run-invocation-limit", type=int, default=None)

    p_generate = sub.add_parser("generate")
    p_generate.add_argument("--run-id", required=True)
    p_generate.add_argument("--timeout-sec", type=int, default=1800)
    p_generate.add_argument("--llm-backend", default="codex-cli")
    p_generate.add_argument("--max-new-dispatches", type=int, default=None)
    p_generate.add_argument("--pause-after-sec", type=int, default=None)
    p_generate.add_argument("--max-workers", type=int, default=None)
    p_generate.add_argument("--runner", default="scripts/python/codex_isolated_model_runner.py")

    p_review = sub.add_parser("review")
    p_review.add_argument("--run-id", required=True)
    p_review.add_argument("--runner", default=None)
    p_review.add_argument("--timeout-sec", type=int, default=1800)

    for name in ("validate", "status"):
        p = sub.add_parser(name)
        p.add_argument("--run-id", required=True)
        if name == "validate":
            p.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
            p.add_argument("--prepared-ref")
            p.add_argument("--candidate")
            p.add_argument("--planning-profile")

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("--run-id", required=True)
    p_apply.add_argument("--confirm", action="store_true")

    _add_audit_and_handoff_subparsers(sub)
    return parser, sub


def _add_audit_and_handoff_subparsers(sub: Any) -> None:
    p_audit = sub.add_parser("audit")
    p_audit.add_argument("--run-id", required=True)
    p_audit.add_argument("--conflict-report", default="")
    p_audit.add_argument("--conflict-report-sha256", default="")
    p_reopen_plan = sub.add_parser("reopen-plan")
    p_reopen_plan.add_argument("--run-id", required=True)
    p_reopen_plan.add_argument("--audit", required=True)
    p_reopen_plan.add_argument("--audit-sha256", required=True)
    p_reopen = sub.add_parser("reopen")
    p_reopen.add_argument("--run-id", required=True)
    p_reopen.add_argument("--plan", required=True)
    p_reopen.add_argument("--plan-sha256", required=True)
    p_handoff = sub.add_parser(
        "rebind-handoff",
        help="rebuild one applicable milestone handoff against the applied MVG manifest and current Chapter 5 readiness",
    )
    p_handoff.add_argument("--run-id", required=True)
    p_handoff.add_argument("--task-id", required=True)
    p_handoff.add_argument("--change-plan", default="")
    p_handoff.add_argument("--out", default="")
    p_verify = sub.add_parser("verify-selection")
    p_verify.add_argument("--run-id", required=True)


def dispatch_legacy_command(root: Path, args: argparse.Namespace) -> dict[str, Any]:
    from _mvg_planning_boundary import handoff_target, planning_targets, run_directory_path, safe_reference

    run_directory_path(root, args.run_id)
    if args.command == "prepare":
        planning_targets(root, args.run_id, args.manifest)
        return pm.prepare(
            root,
            run_id=args.run_id,
            capabilities_path=pm.repo_path(root, args.capabilities),
            task_ids=[str(value) for value in args.task_id],
            manifest_path=pm.repo_path(root, args.manifest),
            allow_unready=bool(args.allow_unready_draft),
            evidence_refs=args.evidence_ref,
            run_invocation_limit=args.run_invocation_limit,
        )
    if args.command == "rebind-handoff" and args.out:
        safe_reference(root, args.out)
        handoff_target(root, args.run_id, root / args.out)
    if args.command == "generate":
        gen_kwargs = {"max_workers": args.max_workers} if args.max_workers is not None else {}
        return pm.generate(
            root, run_id=args.run_id, timeout_sec=args.timeout_sec, llm_backend=args.llm_backend, **gen_kwargs,
        )
    if args.command == "validate":
        return pm.validate(root, run_id=args.run_id)
    if args.command == "review":
        return pm.review(root, run_id=args.run_id, runner=Path(args.runner).resolve(), timeout_sec=args.timeout_sec)
    if args.command == "apply":
        return pm.apply(root, run_id=args.run_id, confirm=bool(args.confirm))
    if args.command in {"audit", "reopen-plan", "reopen"}:
        from _mvg_global_audit import operate

        if args.command == "audit":
            if bool(args.conflict_report) != bool(args.conflict_report_sha256):
                raise ValueError("audit requires both --conflict-report and --conflict-report-sha256")
            options = {
                "conflict_report": str(pm.repo_path(root, args.conflict_report)) if args.conflict_report else None,
                "conflict_report_sha256": args.conflict_report_sha256 or None,
            }
        elif args.command == "reopen-plan":
            options = {"audit_path": args.audit, "audit_sha256": args.audit_sha256}
        else:
            options = {"plan_path": args.plan, "plan_sha256": args.plan_sha256}
        return operate(root, run_id=args.run_id, operation=args.command, **options)
    if args.command == "rebind-handoff":
        return pm.rebind_handoff(
            root,
            run_id=args.run_id,
            task_id=str(args.task_id),
            change_plan_path=pm.repo_path(root, args.change_plan) if args.change_plan else None,
            out_path=pm.repo_path(root, args.out) if args.out else None,
        )
    _path, result = pm._load_run(root, args.run_id)
    return result


EXPORTS = ("_resolve_cli_runner",)
