#!/usr/bin/env python3
"""Capability and MVG planning subparsers for dev_cli."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _register_plan_capabilities_parser(sub: Any, cli_mod: Any) -> None:
    p_cap = sub.add_parser(
        "plan-capabilities",
        help="plan Capabilities from post-Chapter-5 readiness or an explicit task-free 3B contract",
    )
    p_cap.add_argument(
        "--stage",
        required=True,
        choices=[
            "prepare", "generate", "review", "preview-alignment", "align",
            "apply", "validate-candidate", "verify-selection", "status",
        ],
    )
    p_cap.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[2]))
    p_cap.add_argument("--run-id", required=True)
    p_cap.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p_cap.add_argument("--planning-contract", default="")
    p_cap.add_argument("--prepared-ref", default="")
    p_cap.add_argument("--planning-profile", default="")
    p_cap.add_argument("--task-id", action="append", default=[])
    p_cap.add_argument("--allow-unready-draft", action="store_true")
    p_cap.add_argument("--source-manifest", default="logs/ci/task-generation/source-manifest.v1.json")
    p_cap.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    p_cap.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    p_cap.add_argument("--model-batch-char-budget", type=int, default=None, help="override the Capability planner's source batch size")
    p_cap.add_argument("--candidate-retry-limit", type=int, default=2)
    p_cap.add_argument("--review-retry-limit", type=int, default=1)
    p_cap.add_argument("--candidate-budget-sec", type=int, default=2700)
    p_cap.add_argument("--synthesis-budget-sec", type=int, default=1200)
    p_cap.add_argument("--total-budget-sec", type=int, default=13500)
    p_cap.add_argument("--request-limit", type=int, default=96)
    p_cap.add_argument(
        "--runner",
        default=str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py")),
        help="isolated runner; defaults to Codex (or configured Plane B alias for explicit 3B)",
    )
    p_cap.add_argument("--allow-paid-api", action="store_true", help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)")
    p_cap.add_argument("--timeout-sec", type=int, default=2700)
    p_cap.add_argument("--max-new-dispatches", type=int, default=None)
    p_cap.add_argument("--pause-after-sec", type=float, default=None)
    p_cap.add_argument("--max-workers", type=int, default=None)
    p_cap.add_argument("--alignment-override", default="")
    p_cap.add_argument("--candidate", default="")
    p_cap.add_argument("--confirm", action="store_true")
    p_cap.set_defaults(func=cli_mod.cmd_plan_capabilities)


def _register_plan_mvg_parser(sub: Any, cli_mod: Any) -> None:
    p_mvg_plan = sub.add_parser(
        "plan-mvg",
        help="plan from an explicit Capability version or an explicit task-free 3B contract",
    )
    p_mvg_plan.add_argument(
        "--stage",
        required=True,
        choices=[
            "prepare", "generate", "review", "validate", "verify-selection", "apply",
            "rebind-handoff", "status", "audit", "reopen-plan", "reopen",
        ],
    )
    p_mvg_plan.add_argument("--repo-root", default=".")
    p_mvg_plan.add_argument("--run-id", required=True)
    p_mvg_plan.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p_mvg_plan.add_argument("--planning-contract", default="")
    p_mvg_plan.add_argument("--prepared-ref", default="")
    p_mvg_plan.add_argument("--planning-profile", default="")
    p_mvg_plan.add_argument("--candidate", default="")
    p_mvg_plan.add_argument("--capabilities", default="")
    p_mvg_plan.add_argument("--manifest", default="")
    p_mvg_plan.add_argument("--evidence-ref", action="append", default=[])
    p_mvg_plan.add_argument("--task-id", action="append", default=[])
    p_mvg_plan.add_argument("--allow-unready-draft", action="store_true")
    p_mvg_plan.add_argument("--run-invocation-limit", type=int, default=None)
    p_mvg_plan.add_argument("--timeout-sec", type=int, default=1800)
    p_mvg_plan.add_argument("--max-new-dispatches", type=int, default=None)
    p_mvg_plan.add_argument("--pause-after-sec", type=float, default=None)
    p_mvg_plan.add_argument("--max-workers", type=int, default=None)
    p_mvg_plan.add_argument("--llm-backend", default="codex-cli")
    p_mvg_plan.add_argument("--allow-paid-api", action="store_true", help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)")
    p_mvg_plan.add_argument("--runner", default=None, help="isolated runner; defaults to Codex for explicit 3B (or configured Plane B alias) and OpenAI for legacy review")
    p_mvg_plan.add_argument("--confirm", action="store_true")
    p_mvg_plan.add_argument("--change-plan", default="")
    p_mvg_plan.add_argument("--handoff-out", default="")
    p_mvg_plan.add_argument("--conflict-report", default="")
    p_mvg_plan.add_argument("--conflict-report-sha256", default="")
    p_mvg_plan.add_argument("--audit", default="")
    p_mvg_plan.add_argument("--audit-sha256", default="")
    p_mvg_plan.add_argument("--plan", default="")
    p_mvg_plan.add_argument("--plan-sha256", default="")
    p_mvg_plan.set_defaults(func=cli_mod.cmd_plan_mvg)


def register_planning_parsers(sub: Any, cli_mod: Any) -> None:
    """Register Capability and MVG planning subparsers."""

    _register_plan_capabilities_parser(sub, cli_mod)
    _register_plan_mvg_parser(sub, cli_mod)
