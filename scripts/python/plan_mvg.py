#!/usr/bin/env python3
"""Independent post-Capability MVG planning that produces an initial manifest or reviewed cumulative delta."""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any

import _mvg_obligations
from _b_route_operation_scope import scope_guard
from _b_route_planning_runtime import cli_stage
from _mvg_manifest import validate_manifest
from _mvg_requirement_routes import (
    FIELD as ROUTE_FIELD,
    PROJECTION as ROUTE_PROJECTION,
    memberships,
    pair_errors,
    project_routes,
    protocol_errors,
    route_errors,
)
from _plan_mvg_runtime import pm
from _planning_skill_common import (
    atomic_json,
    canonical_sha,
    file_sha,
    inspect_isolated_runner,
    load_json,
    normalized_file_sha,
    parse_model_json,
    repo_path,
    run_isolated_model,
    text_sha,
)

pm.bind(globals())

import _plan_mvg_constants
for _export_name in _plan_mvg_constants.EXPORTS:
    globals()[_export_name] = getattr(_plan_mvg_constants, _export_name)

import _plan_mvg_admission_errors
import _plan_mvg_admission_gate
import _plan_mvg_admission_state
import _plan_mvg_apply
import _plan_mvg_apply_guard
import _plan_mvg_atomic_repair
import _plan_mvg_checkpoint_binding
import _plan_mvg_cli
import _plan_mvg_gen_candidate
import _plan_mvg_gen_candidate_finalize
import _plan_mvg_gen_candidate_loop
import _plan_mvg_gen_pool
import _plan_mvg_gen_select
import _plan_mvg_gen_setup
import _plan_mvg_incumbent
import _plan_mvg_prepare
import _plan_mvg_proposal_norm
import _plan_mvg_review
import _plan_mvg_review_schema
import _plan_mvg_review_workspace
import _plan_mvg_routing_schema
import _plan_mvg_segment_binding
import _plan_mvg_segment_context
import _plan_mvg_segment_merge
import _plan_mvg_segment_refs
import _plan_mvg_segment_routing
import _plan_mvg_segment_schema
import _plan_mvg_segment_scope
import _plan_mvg_segmented_assemble
import _plan_mvg_segmented_batch
import _plan_mvg_segmented_exec
import _plan_mvg_segmented_routing
import _plan_mvg_selection
import _plan_mvg_validate_proposal
import _plan_mvg_validate_run

_HELPER_MODULES = (
    _plan_mvg_constants,
    _plan_mvg_admission_state,
    _plan_mvg_admission_errors,
    _plan_mvg_admission_gate,
    _plan_mvg_review_schema,
    _plan_mvg_selection,
    _plan_mvg_review_workspace,
    _plan_mvg_proposal_norm,
    _plan_mvg_routing_schema,
    _plan_mvg_atomic_repair,
    _plan_mvg_segment_schema,
    _plan_mvg_segment_refs,
    _plan_mvg_segment_routing,
    _plan_mvg_segment_binding,
    _plan_mvg_segment_scope,
    _plan_mvg_segment_merge,
    _plan_mvg_segment_context,
    _plan_mvg_segmented_routing,
    _plan_mvg_segmented_exec,
    _plan_mvg_segmented_assemble,
    _plan_mvg_segmented_batch,
    _plan_mvg_prepare,
    _plan_mvg_incumbent,
    _plan_mvg_gen_setup,
    _plan_mvg_gen_candidate,
    _plan_mvg_gen_candidate_finalize,
    _plan_mvg_gen_candidate_loop,
    _plan_mvg_gen_pool,
    _plan_mvg_gen_select,
    _plan_mvg_validate_proposal,
    _plan_mvg_review,
    _plan_mvg_validate_run,
    _plan_mvg_checkpoint_binding,
    _plan_mvg_apply_guard,
    _plan_mvg_apply,
    _plan_mvg_cli,
)
for _helper_mod in _HELPER_MODULES:
    for _export_name in getattr(_helper_mod, "EXPORTS", ()):
        globals()[_export_name] = getattr(_helper_mod, _export_name)


def prepare(
    root: Path,
    *,
    run_id: str,
    capabilities_path: Path,
    task_ids: list[str],
    manifest_path: Path | None,
    allow_unready: bool,
    evidence_refs: list[str] | None = None,
    run_invocation_limit: int | None = None,
) -> dict[str, Any]:
    """Prepare an MVG run and persist one diagnostic for every pre-run failure."""
    run_dir = _run_dir(root, run_id)
    if manifest_path is not None:
        from _mvg_planning_boundary import planning_targets, reject
        try:
            reference = manifest_path.relative_to(root.resolve()).as_posix() if manifest_path.is_absolute() else manifest_path.as_posix()
        except ValueError:
            reject(root, "manifest_outside_repository", run_id=run_id, target=str(manifest_path))
        manifest_path, _ = planning_targets(root, run_id, reference)
    diagnostic = run_dir / "input-freshness.json"
    try:
        if not (run_dir / "run.json").is_file():
            diagnostic.unlink(missing_ok=True)
        return _prepare_impl(
            root,
            run_id=run_id,
            capabilities_path=capabilities_path,
            task_ids=task_ids,
            manifest_path=manifest_path,
            allow_unready=allow_unready,
            evidence_refs=evidence_refs,
            run_invocation_limit=run_invocation_limit,
        )
    except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError, RuntimeError) as exc:
        if not (run_dir / "run.json").is_file() and (
            not diagnostic.is_file() or load_json(diagnostic, {}).get("status") != "blocked"
        ):
            run_dir.mkdir(parents=True, exist_ok=True)
            atomic_json(run_dir / "input-freshness.json", {
                "status": "blocked",
                "run_id": run_id,
                "analysis_identity_sha256": None,
                "drift": ["prepare:" + _compact_exception_message(exc)],
            })
        raise


def generate(
    root: Path,
    *,
    run_id: str,
    timeout_sec: int,
    llm_backend: str,
    segmented: bool = True,
    max_workers: int | None = None,
) -> dict[str, Any]:
    """Serialize fresh incremental generation before any run state mutation."""
    from _mvg_capability_selection import resolve_3b_max_workers
    resolve_3b_max_workers(max_workers)
    run_path, state = _load_run(root, run_id)
    if state.get("generation_strategy") == "capability-local-selection.v1":
        from _mvg_capability_checkpoint import coordinator_lock, recover_commit_outcome
        from _mvg_capability_recovery import operation_lock
        from _mvg_capability_selection import verified_prefix
        with operation_lock(root, state), coordinator_lock(run_path.parent):
            run_path, state = _load_run(root, run_id)
            recover_commit_outcome(run_path.parent, state, verify=lambda: verified_prefix(root, run_path.parent, state))
            return _generate(
                root, run_id=run_id, timeout_sec=timeout_sec,
                llm_backend=llm_backend, segmented=segmented, max_workers=max_workers,
            )
    return _generate(
        root, run_id=run_id, timeout_sec=timeout_sec,
        llm_backend=llm_backend, segmented=segmented, max_workers=max_workers,
    )


def apply(root: Path, *, run_id: str, confirm: bool) -> dict[str, Any]:
    if not confirm:
        raise ValueError("MVG planning apply requires --confirm")
    _reject_if_legacy_a_write_revoked(root)
    _, state = _load_run(root, run_id)
    _require_unblocked_selection(state)
    from _mvg_capability_recovery import operation_lock
    with operation_lock(root, state):
        owner = {"kind": "mvg", "run_id": run_id, "journal_path": "logs/ci/mvg-planning/" + run_id + "/apply-journal.json"}
        with scope_guard(root, (), prepare_under_lease=lambda: None, legacy_owner=owner):
            return _apply_impl(root, run_id=run_id)


def rebind_handoff(
    root: Path,
    *,
    run_id: str,
    task_id: str,
    change_plan_path: Path | None,
    out_path: Path | None,
) -> dict[str, Any]:
    _reject_if_legacy_a_write_revoked(root)
    _, state = _load_run(root, run_id)
    from _mvg_capability_recovery import operation_lock
    owner = {"kind": "mvg-rebind", "run_id": run_id, "journal_path": "logs/ci/mvg-planning/" + run_id + "/apply-journal.json"}
    with operation_lock(root, state):
        with scope_guard(root, (), prepare_under_lease=lambda: None, legacy_owner=owner):
            return _rebind_handoff_impl(
                root, run_id=run_id, task_id=task_id,
                change_plan_path=change_plan_path, out_path=out_path,
            )


def build_parser() -> argparse.ArgumentParser:
    parser, sub = _plan_mvg_cli.build_base_parser(description=__doc__)
    for runtime_name in ("generate", "review", "status", "verify-selection"):
        runtime_parser = sub.choices[runtime_name]
        runtime_parser.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
        runtime_parser.add_argument("--prepared-ref")
        runtime_parser.add_argument("--planning-profile")
    for sub_parser in sub.choices.values():
        sub_parser.add_argument(
            "--allow-paid-api",
            action="store_true",
            default=argparse.SUPPRESS,
            help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)",
        )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if bool(getattr(args, "allow_paid_api", False)) or (
        str(os.environ.get("NEWROGUE_ALLOW_PAID_API") or os.environ.get("SC_ALLOW_PAID_API") or "")
        .strip().lower() in {"1", "true", "yes"}
    ):
        os.environ["NEWROGUE_ALLOW_PAID_API"] = "1"
    root = Path(args.repo_root).absolute()
    try:
        if hasattr(args, "runner"):
            args.runner = _resolve_cli_runner(
                args.runner, root,
                input_stage=str(getattr(args, "input_stage", "legacy") or "legacy"),
                command=str(args.command),
            )
        runtime_result = cli_stage(args, planner="mvg")
        if runtime_result is not None:
            print(json.dumps(runtime_result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "validate":
            from _b_route_candidate import from_cli
            stage_result = from_cli(args, planner="mvg")
            if stage_result is not None:
                print(json.dumps(stage_result, ensure_ascii=False, indent=2))
                return stage_result["exit_code"]
        if args.command == "prepare":
            from _b_route_3b_segmented_input import prepare_from_cli
            stage_result = prepare_from_cli(root, args, planner="mvg")
            if stage_result is not None:
                print(json.dumps(stage_result, ensure_ascii=False, indent=2))
                return stage_result["exit_code"]
            if not args.capabilities or not args.manifest:
                raise ValueError("legacy MVG prepare requires --capabilities and --manifest")
        result = _plan_mvg_cli.dispatch_legacy_command(root, args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        payload: dict[str, Any] = {"status": "blocked", "reason": str(exc)}
        if isinstance(exc, (MVGReviewAttemptBudgetError, MVGReviewPreparationError)):
            payload.update({
                "stage": "review", "error_type": exc.error_type,
                "attempts_used": exc.attempts_used, "attempt_limit": exc.attempt_limit,
                "last_error": exc.last_error, "proposal_preserved": True,
            })
        print(json.dumps(payload, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
