#!/usr/bin/env python3
"""Developer CLI entry for the Godot+C# template.

This script provides stable subcommands that other tools (BMAD,
task-master-ai, Claude Code, Codex.CLI) can call instead of
reconstructing long Python/PowerShell commands.

All output messages are in English to keep logs uniform.
"""

from __future__ import annotations

import argparse
import importlib
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

_SHARED_FAST_DISPATCH: dict[str, tuple[str, str]] = {
    "b-route-sources": ("account_b_route_sources", "main"),
    "b-route-adoption": ("b_route_adoption", "main"),
    "b-route-task-preview": ("preview_b_route_task_changes", "main"),
    "b-route-task-origin": ("resolve_b_route_task_origin", "main"),
    "b-route-input-set": ("resolve_b_route_input_set", "main"),
    "b-route-stage5-obligations": ("bind_b_route_stage5_obligations", "main"),
    "b-route-chapter5-readiness": ("reconcile_b_route_chapter5_readiness", "main"),
    "b-route-chapter6-gate": ("check_b_route_chapter6_gate", "main"),
    "b-route-defect-routing": ("check_b_route_defect_routing", "main"),
    "b-route-chapter7-slice": ("check_b_route_chapter7_slice", "main"),
    "b-route-entrypoint-parity": ("check_b_route_entrypoint_parity", "main"),
    "b-route-impact-closure": ("compute_b_route_impact_closure", "main"),
    "b-route-verification-scope": ("build_b_route_verification_scope", "main"),
    "b-route-completion-verdict": ("check_b_route_completion_verdict", "main"),
    "b-route-knowledge-projection": ("query_b_route_knowledge_projection", "main"),
    "b-route-planning-page": ("query_b_route_planning_page", "main"),
    "b-route-observability": ("query_b_route_observability", "main"),
    "b-route-consumer-alignment": ("audit_b_route_consumer_alignment", "main"),
    "b-route-e2e-matrix": ("verify_b_route_e2e_fault_matrix", "main"),
    "b-route-reward-scope": ("inventory_b_route_reward_scope", "main"),
    "b-route-reward-adoption-verify": ("verify_b_route_reward_no_task_adoption", "main"),
    "b-route-reward-binding-verify": ("verify_b_route_reward_incremental_binding", "main"),
    "b-route-reward-core-verify": ("verify_b_route_reward_core_commands", "main"),
    "b-route-reward-adapter-verify": ("verify_b_route_reward_thin_adapter", "main"),
    "b-route-reward-continue-verify": ("verify_b_route_reward_continue_recovery", "main"),
    "b-route-reward-dual-path-verify": ("verify_b_route_reward_dual_path_evidence", "main"),
    "b-route-default-switch": ("verify_b_route_default_switch", "switch_main"),
    "b-route-default-switch-verify": ("verify_b_route_default_switch", "main"),
    "b-route-a-exit-gate": ("check_b_route_a_exit_gate", "main"),
    "b-route-a-revocation": ("revoke_b_route_a_compatibility", "main"),
    "b-route-migration-closeout": ("verify_b_route_migration_closeout", "main"),
}

_CLI_MAIN_FAST_DISPATCH: dict[str, tuple[str, str]] = {
    **_SHARED_FAST_DISPATCH,
    "b-route-task-compile": ("compile_b_route_tasks", "main"),
    "b-route-chapter4-binding": ("refine_b_route_chapter4_binding", "main"),
}

_FUNC_MAIN_FAST_DISPATCH: dict[str, tuple[str, str]] = {
    **_SHARED_FAST_DISPATCH,
    "b-route-preflight": ("preflight_b_route_migration", "main"),
}

_NO_BYTECODE_SUBCOMMANDS: frozenset[str] = frozenset(_CLI_MAIN_FAST_DISPATCH) | {
    "b-route-preflight",
    "run-mvg-acceptance",
}

# The read-only command must not create bytecode even without Python -B.
if len(sys.argv) > 1 and sys.argv[1] in _NO_BYTECODE_SUBCOMMANDS:
    sys.dont_write_bytecode = True


def _invoke_fast_dispatch(table: Mapping[str, tuple[str, str]], cmd_name: str, rest_argv: list[str]) -> int:
    module_name, fn_name = table[cmd_name]
    target_fn = getattr(importlib.import_module(module_name), fn_name)
    return int(target_fn(rest_argv))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] in _CLI_MAIN_FAST_DISPATCH:
    raise SystemExit(_invoke_fast_dispatch(_CLI_MAIN_FAST_DISPATCH, sys.argv[1], sys.argv[2:]))

from dev_cli_builders import DEFAULT_GATE_BUNDLE_TASK_FILES  # noqa: E402
from local_hard_checks_harness import run_local_hard_checks  # noqa: E402
from solution_resolver import resolve_solution_path, resolve_test_solution_path  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        self._ns = namespace

    def __getattr__(self, name: str) -> Any:
        return self._ns[name]


def run(cmd: list[str]) -> int:
    """Run a subprocess and return its exit code."""

    print(f"[dev_cli] running: {' '.join(cmd)}")
    proc = subprocess.run(cmd, text=True)
    return proc.returncode


def _create_openai_image_client(*, api_key: str, base_url: str, timeout: float):
    try:
        from openai import OpenAI  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"failed to import openai SDK: {exc}") from exc

    kwargs: dict[str, object] = {
        "api_key": api_key,
        "timeout": timeout,
    }
    if base_url:
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs)


_CLI_PROXY = _LiveModuleProxy(globals())

from _dev_cli_handlers_b_route import B_ROUTE_HANDLERS  # noqa: E402
from _dev_cli_handlers_core import (  # noqa: E402
    _acceptance_preflight_out_dir,
    _build_acceptance_preflight_cmd,
    _enforce_dev_cli_task_gate,
    _has_b_route_presence,
    _read_prompt,
    bind_core_handlers,
)
from _dev_cli_handlers_workflow import bind_workflow_handlers  # noqa: E402

globals().update(bind_core_handlers(_CLI_PROXY))
globals().update(bind_workflow_handlers(_CLI_PROXY))
globals().update(B_ROUTE_HANDLERS)


def _precreate_epic3_parsers(sub: Any, helps: Mapping[str, str]) -> dict[str, argparse.ArgumentParser]:
    return {
        "b-route-task-preview": sub.add_parser("b-route-task-preview", help=helps["b-route-task-preview"]),
        "b-route-task-compile": sub.add_parser("b-route-task-compile", help=helps["b-route-task-compile"]),
        "b-route-task-origin": sub.add_parser("b-route-task-origin", help=helps["b-route-task-origin"]),
        "b-route-chapter4-binding": sub.add_parser("b-route-chapter4-binding", help=helps["b-route-chapter4-binding"]),
        "b-route-input-set": sub.add_parser("b-route-input-set", help=helps["b-route-input-set"]),
        "b-route-stage5-obligations": sub.add_parser("b-route-stage5-obligations", help=helps["b-route-stage5-obligations"]),
        "b-route-chapter5-readiness": sub.add_parser("b-route-chapter5-readiness", help=helps["b-route-chapter5-readiness"]),
        "b-route-chapter6-gate": sub.add_parser("b-route-chapter6-gate", help=helps["b-route-chapter6-gate"]),
        "b-route-defect-routing": sub.add_parser("b-route-defect-routing", help=helps["b-route-defect-routing"]),
        "b-route-chapter7-slice": sub.add_parser("b-route-chapter7-slice", help=helps["b-route-chapter7-slice"]),
        "b-route-entrypoint-parity": sub.add_parser("b-route-entrypoint-parity", help=helps["b-route-entrypoint-parity"]),
    }


def build_parser() -> argparse.ArgumentParser:
    from _dev_cli_parsers_b_route import register_b_route_parsers
    from _dev_cli_parsers_core import register_core_parsers
    from _dev_cli_parsers_workflow import register_workflow_parsers

    parser = argparse.ArgumentParser(
        description="Dev CLI for Godot+C# template (AI-friendly entrypoint)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    register_b_route_parsers(sub, _CLI_PROXY, precreate_epic3=_precreate_epic3_parsers)
    register_core_parsers(sub, _CLI_PROXY)
    register_workflow_parsers(sub, _CLI_PROXY)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] in _FUNC_MAIN_FAST_DISPATCH:
        sys.dont_write_bytecode = True
        return _invoke_fast_dispatch(_FUNC_MAIN_FAST_DISPATCH, arguments[0], arguments[1:])
    parser = build_parser()
    args = parser.parse_args(arguments)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        return 1
    return func(args)


if __name__ == "__main__":
    sys.exit(main())
