#!/usr/bin/env python3
"""CLI runner resolution, argument parser builders, and legacy command dispatch for Capability planning."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any


def _resolve_cli_runner(raw_runner: str | None, root: Path, *, input_stage: str) -> str:
    aliases = {
        "auto": None,
        "codex": "codex",
        "gemini": "gemini",
        "codex-cli": "codex",
        "gemini-cli": "gemini",
    }
    default_codex = str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py"))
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
        if (
            "NEWROGUE_LLM_ROUTING_PATH" not in routing_env
            and (root / "docs/workflows/llm-routing.json").is_file()
        ):
            routing_env["NEWROGUE_LLM_ROUTING_PATH"] = str(
                (root / "docs/workflows/llm-routing.json").resolve()
            )
        requested = aliases[lowered] if lowered in aliases else None
        return str(resolve_plane_b_runner(tool_root, requested, env=routing_env))
    if input_stage == "3b" and (raw_str is None or raw_str in default_codex_set):
        return default_codex
    return raw_str if raw_str else default_codex


def _add_prepare_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser("prepare")
    p.add_argument("--run-id", required=True)
    p.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p.add_argument("--planning-contract")
    p.add_argument("--task-id", action="append", default=[])
    p.add_argument("--allow-unready-draft", action="store_true")
    p.add_argument("--source-manifest", default="logs/ci/task-generation/source-manifest.v1.json")
    p.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    p.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    # Keep each evidence request below the practical context/latency ceiling
    # after the shared readiness context is added. No evidence is truncated;
    # this only increases the number of complete source batches.
    p.add_argument("--model-batch-char-budget", type=int, default=80000)
    p.add_argument("--candidate-retry-limit", type=int, default=2)
    p.add_argument("--review-retry-limit", type=int, default=1)
    p.add_argument("--candidate-budget-sec", type=int, default=2700)
    p.add_argument("--synthesis-budget-sec", type=int, default=1200)
    p.add_argument("--total-budget-sec", type=int, default=13500)
    p.add_argument("--request-limit", type=int, default=96)


def _add_stage_parsers(
    sub: argparse._SubParsersAction[argparse.ArgumentParser], default_runner: str,
) -> None:
    for name in ("generate", "review"):
        p_stage = sub.add_parser(name)
        p_stage.add_argument("--run-id", required=True)
        p_stage.add_argument("--runner", default=default_runner)
        p_stage.add_argument("--timeout-sec", type=int, default=2700)
        if name == "generate":
            p_stage.add_argument("--max-new-dispatches", type=int, default=None)
            p_stage.add_argument("--pause-after-sec", type=int, default=None)
            p_stage.add_argument("--max-workers", type=int, default=None)

    p_preview = sub.add_parser("preview-alignment")
    p_preview.add_argument("--run-id", required=True)

    p_align = sub.add_parser("align")
    p_align.add_argument("--run-id", required=True)
    p_align.add_argument("--runner", default=default_runner)
    p_align.add_argument("--timeout-sec", type=int, default=2700)

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("--run-id", required=True)
    p_apply.add_argument("--alignment-override", default="")
    p_apply.add_argument("--confirm", action="store_true")

    p_validate = sub.add_parser("validate-candidate")
    p_validate.add_argument("--run-id", required=True)
    p_validate.add_argument("--candidate", required=True)
    p_validate.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p_validate.add_argument("--prepared-ref")

    p_status = sub.add_parser("status")
    p_status.add_argument("--run-id", required=True)

    p_verify = sub.add_parser("verify-selection")
    p_verify.add_argument("--run-id", required=True)


def build_base_parser(
    description: str | None = None, default_runner: str | None = None,
) -> tuple[argparse.ArgumentParser, argparse._SubParsersAction[argparse.ArgumentParser]]:
    runner_path = default_runner or str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py"))
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument(
        "--allow-paid-api",
        action="store_true",
        help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    _add_prepare_parser(sub)
    _add_stage_parsers(sub, runner_path)
    return parser, sub


def dispatch_legacy_command(cap: Any, root: Path, args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "prepare":
        return cap.prepare(
            root,
            run_id=args.run_id,
            task_ids=[str(value) for value in args.task_id],
            allow_unready=bool(args.allow_unready_draft),
            source_manifest=cap.repo_path(root, args.source_manifest),
            ledger=cap.repo_path(root, args.ledger),
            semantics=cap.repo_path(root, args.semantics),
            model_batch_char_budget=args.model_batch_char_budget,
            candidate_retry_limit=args.candidate_retry_limit,
            review_retry_limit=args.review_retry_limit,
            candidate_budget_sec=args.candidate_budget_sec,
            synthesis_budget_sec=args.synthesis_budget_sec,
            total_budget_sec=args.total_budget_sec,
            request_limit=args.request_limit,
        )
    if args.command == "generate":
        return cap.generate(root, run_id=args.run_id, runner=Path(args.runner).resolve(), timeout_sec=args.timeout_sec)
    if args.command == "review":
        return cap.review(root, run_id=args.run_id, runner=Path(args.runner).resolve(), timeout_sec=args.timeout_sec)
    if args.command == "preview-alignment":
        return cap.preview_alignment(root, run_id=args.run_id)
    if args.command == "align":
        return cap.align_with_llm(root, run_id=args.run_id, runner=Path(args.runner).resolve(), timeout_sec=args.timeout_sec)
    if args.command == "apply":
        override = cap.repo_path(root, args.alignment_override) if args.alignment_override else None
        return cap.apply(root, run_id=args.run_id, alignment_override=override, confirm=bool(args.confirm))
    if args.command == "validate-candidate":
        _path, state = cap._load_run(root, args.run_id)
        run_dir = cap._run_dir(root, args.run_id)
        ledger = cap.load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
        candidate = cap.normalize_candidate_for_validation(
            cap.load_json(cap.repo_path(root, args.candidate), {}), ledger,
        )
        errors = cap.validate_candidate(
            candidate,
            ledger,
            cap.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {}),
            str(state["analysis_identity_sha256"]),
        )
        return {"status": "passed" if not errors else "blocked", "errors": errors}
    _path, result = cap._load_run(root, args.run_id)
    return result
