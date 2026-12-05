#!/usr/bin/env python3
"""Core CI, gate, smoke, preflight, and image-generation subparsers for dev_cli."""

from __future__ import annotations

from typing import Any


def _register_ci_and_gate_parsers(sub: Any, cli_mod: Any) -> None:
    p_ci = sub.add_parser(
        "run-ci-basic",
        help="run hard gate bundle first; optionally append legacy ci_pipeline preflight",
    )
    p_ci.add_argument("--solution", default="auto")
    p_ci.add_argument("--configuration", default="Debug")
    p_ci.add_argument("--godot-bin", default="")
    p_ci.add_argument("--delivery-profile", default="")
    p_ci.add_argument("--task-file", action="append", default=[])
    p_ci.add_argument("--out-dir", default="")
    p_ci.add_argument("--run-id", default="")
    p_ci.add_argument("--legacy-preflight", action="store_true")
    p_ci.set_defaults(func=cli_mod.cmd_run_ci_basic)

    p_qg = sub.add_parser("run-quality-gates", help="run quality_gates.py all with optional GdUnit hard and smoke")
    p_qg.add_argument("--solution", default="auto")
    p_qg.add_argument("--configuration", default="Debug")
    p_qg.add_argument("--build-solutions", action="store_true")
    p_qg.add_argument("--godot-bin", default="")
    p_qg.add_argument("--delivery-profile", default="")
    p_qg.add_argument("--task-file", action="append", default=[])
    p_qg.add_argument("--out-dir", default="")
    p_qg.add_argument("--run-id", default="")
    p_qg.add_argument("--gdunit-hard", action="store_true")
    p_qg.add_argument("--smoke", action="store_true")
    p_qg.set_defaults(func=cli_mod.cmd_run_quality_gates)

    p_lh = sub.add_parser(
        "run-local-hard-checks",
        help="run gate bundle hard + run_dotnet; append gdunit/smoke when --godot-bin is provided",
    )
    p_lh.add_argument("--solution", default="auto")
    p_lh.add_argument("--configuration", default="Debug")
    p_lh.add_argument("--godot-bin", default="")
    p_lh.add_argument("--delivery-profile", default="")
    p_lh.add_argument("--task-file", action="append", default=[])
    p_lh.add_argument("--out-dir", default="")
    p_lh.add_argument("--run-id", default="")
    p_lh.add_argument("--timeout-sec", type=int, default=5)
    p_lh.add_argument(
        "--skip-project-health",
        action="store_true",
        help="skip the repo-health prelude; required when local hard checks run as a Chapter 6 side effect",
    )
    p_lh.set_defaults(func=cli_mod.cmd_run_local_hard_checks)

    p_lhp = sub.add_parser(
        "run-local-hard-checks-preflight",
        help="run gate bundle hard + run_dotnet preflight before full local-hard-checks",
    )
    p_lhp.add_argument("--solution", default="auto")
    p_lhp.add_argument("--configuration", default="Debug")
    p_lhp.add_argument("--delivery-profile", default="")
    p_lhp.add_argument("--task-file", action="append", default=[])
    p_lhp.add_argument("--out-dir", default="")
    p_lhp.add_argument("--run-id", default="")
    p_lhp.set_defaults(func=cli_mod.cmd_run_local_hard_checks_preflight)


def _register_godot_and_preflight_parsers(sub: Any, cli_mod: Any) -> None:
    p_gh = sub.add_parser("run-gdunit-hard", help="run hard GdUnit set (Adapters/Config + Security)")
    p_gh.add_argument("--godot-bin", required=True)
    p_gh.set_defaults(func=cli_mod.cmd_run_gdunit_hard)

    p_gf = sub.add_parser("run-gdunit-full", help="run broad GdUnit tests (Adapters+Security+Integration+UI)")
    p_gf.add_argument("--godot-bin", required=True)
    p_gf.set_defaults(func=cli_mod.cmd_run_gdunit_full)

    p_gi = sub.add_parser(
        "generate-image",
        help="generate one image through the OpenAI-compatible image endpoint used by asset skills",
    )
    p_gi.add_argument("--prompt", default="")
    p_gi.add_argument("--prompt-file", default="")
    p_gi.add_argument("--out", required=True)
    p_gi.add_argument("--manifest-out", default="")
    p_gi.add_argument("--model", default="")
    p_gi.add_argument("--group", default="")
    p_gi.add_argument("--size", default="1024x1024")
    p_gi.add_argument("--quality", default="high")
    p_gi.add_argument("--output-format", default="png")
    p_gi.add_argument("--response-format", default="b64_json")
    p_gi.add_argument("--background", default="")
    p_gi.add_argument("--api-key-env", default="AIARTMIRROR_API_KEY")
    p_gi.add_argument("--base-url", default="")
    p_gi.add_argument("--timeout", type=float, default=120.0)
    p_gi.add_argument("--dry-run", action="store_true")
    p_gi.set_defaults(func=cli_mod.cmd_generate_image)

    p_pf = sub.add_parser("run-preflight", help="run local pre-flight checks (dotnet --info + core tests)")
    p_pf.add_argument("--test-project", default="Game.Core.Tests/Game.Core.Tests.csproj")
    p_pf.add_argument("--configuration", default="Debug")
    p_pf.set_defaults(func=cli_mod.cmd_run_preflight)

    p_ap = sub.add_parser(
        "run-acceptance-preflight",
        help="run validate_acceptance_refs + validate_acceptance_anchors as one lightweight task preflight",
    )
    p_ap.add_argument("--task-id", default="")
    p_ap.add_argument("--stage", default="refactor", choices=["red", "green", "refactor"])
    p_ap.add_argument("--out-dir", default="")
    p_ap.set_defaults(func=cli_mod.cmd_run_acceptance_preflight)

    p_sm = sub.add_parser("run-smoke-strict", help="run strict headless smoke against Main scene")
    p_sm.add_argument("--godot-bin", required=True)
    p_sm.add_argument("--timeout-sec", type=int, default=5)
    p_sm.set_defaults(func=cli_mod.cmd_run_smoke_strict)


def register_core_parsers(sub: Any, cli_mod: Any) -> None:
    """Register core CI, gate, Godot, image, and preflight subparsers."""

    _register_ci_and_gate_parsers(sub, cli_mod)
    _register_godot_and_preflight_parsers(sub, cli_mod)
