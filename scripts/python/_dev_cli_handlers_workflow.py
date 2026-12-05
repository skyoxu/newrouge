#!/usr/bin/env python3
"""Workflow, prototype, project-health, and knowledge handlers for dev_cli."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

from _dev_cli_handlers_core import _enforce_dev_cli_task_gate, _has_b_route_presence, _resolve_cli_mod
from dev_cli_builders import (
    build_apply_chapter7_status_patch_cmd,
    build_chapter6_route_cmd,
    build_check_directory_boundaries_cmd,
    build_create_prototype_scene_cmd,
    build_detect_project_stage_cmd,
    build_doctor_project_cmd,
    build_inspect_run_cmd,
    build_new_decision_log_cmd,
    build_new_execution_plan_cmd,
    build_plan_capabilities_cmd,
    build_plan_mvg_cmd,
    build_project_health_scan_cmd,
    build_resume_task_cmd,
    build_run_chapter7_backlog_gap_cmd,
    build_run_chapter7_ui_wiring_cmd,
    build_run_mvg_acceptance_cmd,
    build_run_prototype_tdd_cmd,
    build_run_prototype_workflow_cmd,
    build_run_single_task_chapter6_cmd,
    build_serve_project_health_cmd,
)

_BUILDER_DISPATCH_SPECS: tuple[tuple[str, Callable[[argparse.Namespace], list[str]], str], ...] = (
    ("cmd_new_execution_plan", build_new_execution_plan_cmd, "Create a new execution plan scaffold."),
    ("cmd_new_decision_log", build_new_decision_log_cmd, "Create a new decision log scaffold."),
    ("cmd_resume_task", build_resume_task_cmd, "Build a task-scoped recovery summary from the latest artifacts."),
    ("cmd_inspect_run", build_inspect_run_cmd, "Inspect the latest local harness run and emit a recovery summary."),
    ("cmd_chapter6_route", build_chapter6_route_cmd, "Route Chapter 6 rerun/stop-loss decisions through the stable recovery entrypoint."),
    ("cmd_run_single_task_chapter6", build_run_single_task_chapter6_cmd, "Run the Chapter 6 single-task orchestrator."),
    ("cmd_plan_capabilities", build_plan_capabilities_cmd, "Run the post-Chapter-5 Capability planning stage machine."),
    ("cmd_plan_mvg", build_plan_mvg_cmd, "Run the independent post-Capability MVG planning stage machine."),
    ("cmd_run_chapter7_ui_wiring", build_run_chapter7_ui_wiring_cmd, "Run the Chapter 7 UI wiring orchestrator."),
    ("cmd_run_chapter7_backlog_gap", build_run_chapter7_backlog_gap_cmd, "Run the Chapter 7 backlog-gap analyzer."),
    ("cmd_apply_chapter7_status_patch", build_apply_chapter7_status_patch_cmd, "Apply or dry-run a Chapter 7 task status patch contract."),
    ("cmd_run_prototype_tdd", build_run_prototype_tdd_cmd, "Run a lightweight prototype-lane TDD loop."),
    ("cmd_run_prototype_workflow", build_run_prototype_workflow_cmd, "Run the top-level prototype workflow router."),
    ("cmd_create_prototype_scene", build_create_prototype_scene_cmd, "Create a minimal Godot prototype scene scaffold."),
    ("cmd_detect_project_stage", build_detect_project_stage_cmd, "Detect the current repo stage and refresh project-health artifacts."),
    ("cmd_doctor_project", build_doctor_project_cmd, "Run project doctor checks and refresh project-health artifacts."),
    ("cmd_check_directory_boundaries", build_check_directory_boundaries_cmd, "Run deterministic directory responsibility checks."),
    ("cmd_project_health_scan", build_project_health_scan_cmd, "Run the full project-health scan and refresh the dashboard."),
    ("cmd_serve_project_health", build_serve_project_health_cmd, "Serve the local project-health dashboard on 127.0.0.1."),
)


def _make_builder_handler(
    name: str,
    builder: Callable[[argparse.Namespace], list[str]],
    doc: str,
    cli_mod: Any,
) -> Callable[[argparse.Namespace], int]:
    def _handler(args: argparse.Namespace) -> int:
        return _resolve_cli_mod(cli_mod).run(builder(args))

    _handler.__name__ = name
    _handler.__doc__ = doc
    return _handler


def cmd_init_knowledge_catalog(args: argparse.Namespace) -> int:
    from init_knowledge_catalog import initialize

    result = initialize(Path(args.repo_root).resolve(), args.force, args.validate)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") == "ok" else 1


def cmd_generate_knowledge_links(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    if bool(args.write_task_refs):
        if _has_b_route_presence(root):
            print(
                "[generate-knowledge-links] BLOCKED by b-route-chapter6-gate: "
                "--write-task-refs is forbidden on B-route repositories",
                file=sys.stderr,
            )
            payload = {
                "ok": False,
                "reason_code": "conflict",
                "reason": "b_route_global_task_ref_write_forbidden",
                "return_stage": "3C",
                "runtime_verified": False,
                "default_b_enabled": False,
            }
            print(json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
            return 2
        for tid in list(args.task_ids or []):
            blocked_rc = _enforce_dev_cli_task_gate(root, str(tid), consumer="generate-knowledge-links")
            if blocked_rc is not None:
                return blocked_rc
    from generate_knowledge_links import generate

    print(json.dumps(generate(root, set(args.task_ids or []), args.write_task_refs), ensure_ascii=False))
    return 0


def cmd_chapter6_knowledge(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    blocked_rc = _enforce_dev_cli_task_gate(root, str(args.task_id), consumer="chapter6-knowledge")
    if blocked_rc is not None:
        return blocked_rc
    from dev_cli_builders import enforce_paid_api_opt_in

    enforce_paid_api_opt_in(
        args.llm_backend,
        allow_paid_api=getattr(args, "allow_paid_api", False),
        repo_root=args.repo_root,
    )
    from chapter6_knowledge import run as run_knowledge

    result = run_knowledge(root, str(args.task_id), args.write_task_refs, args.semantic, args.llm_backend)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") == "knowledge_captured" else 1


def cmd_publish_chapter6_semantics(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve()
    blocked_rc = _enforce_dev_cli_task_gate(root, str(args.task_id), consumer="publish-chapter6-semantics")
    if blocked_rc is not None:
        return blocked_rc
    from chapter6_semantic_publication import publish

    try:
        result = publish(
            root,
            str(args.task_id),
            candidate_sha256=args.candidate_sha256,
            reviewed_by=args.reviewed_by,
            review_note=args.review_note,
            confirm=args.confirm,
        )
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _strip_leading_dash_dash(raw_command: list[str] | None) -> list[str]:
    command = list(raw_command or [])
    return command[1:] if command and command[0] == "--" else command


def cmd_run_chapter3_guarded(args: argparse.Namespace) -> int:
    """Run one scripted Chapter 3 command inside the start/end attempt guard."""

    from run_chapter3_guarded import run_guarded

    try:
        rc, result = run_guarded(
            Path(args.repo_root).resolve(),
            trigger_run_id=args.trigger_run_id,
            command=_strip_leading_dash_dash(args.command),
            triplet_status_on_success=args.triplet_status_on_success,
            write_planning=bool(args.write_planning_artifacts),
            publish_if_eligible=bool(args.publish_if_eligible),
        )
    except ValueError as exc:
        print(
            json.dumps(
                {
                    "schema_version": "chapter3.guarded-run-summary.v1",
                    "status": "failed",
                    "trigger_run_id": args.trigger_run_id,
                    "reason": str(exc),
                },
                ensure_ascii=False,
            )
        )
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return rc


def cmd_run_chapter5_guarded(args: argparse.Namespace) -> int:
    """Run one scripted Chapter 5 command inside the start/end attempt guard."""

    from run_chapter5_guarded import run_guarded

    try:
        rc, result = run_guarded(
            Path(args.repo_root).resolve(),
            trigger_run_id=args.trigger_run_id,
            command=_strip_leading_dash_dash(args.command),
            write_planning=bool(args.write_planning_artifacts),
            publish_if_eligible=bool(args.publish_if_eligible),
        )
    except ValueError as exc:
        print(
            json.dumps(
                {
                    "schema_version": "chapter5.guarded-run-summary.v1",
                    "status": "failed",
                    "trigger_run_id": args.trigger_run_id,
                    "reason": str(exc),
                },
                ensure_ascii=False,
            )
        )
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return rc


def cmd_refresh_knowledge(args: argparse.Namespace) -> int:
    """Refresh a registered Chapter closure topology attempt/stable view."""

    from refresh_chapter_knowledge import begin_run_attempt, run as refresh

    root = Path(args.repo_root).resolve()
    try:
        if bool(args.begin_run):
            if args.write_planning_artifacts or args.publish_if_eligible:
                raise ValueError("--begin-run cannot write planning artifacts or publish")
            result = begin_run_attempt(root, source=args.source, trigger_run_id=args.trigger_run_id)
        else:
            result = refresh(
                root,
                source=args.source,
                trigger_run_id=args.trigger_run_id,
                refresh_local=bool(args.refresh_local),
                write_planning=bool(args.write_planning_artifacts),
                publish_if_eligible=bool(args.publish_if_eligible),
                triplet_status=args.triplet_status,
                source_manifest_path=root / args.source_manifest,
                ledger_path=root / args.ledger,
                semantics_path=root / args.semantics,
                capabilities_path=root / args.capabilities,
                edges_path=root / args.edges,
                candidates_path=root / args.candidates,
                report_path=root / args.report,
                coverage_path=root / args.coverage,
                triplet_attestation_path=root / args.triplet_attestation,
                reconciliation_path=root / args.reconciliation,
                readiness_path=root / args.readiness,
            )
    except ValueError as exc:
        print(
            json.dumps(
                {
                    "source": args.source,
                    "trigger_run_id": args.trigger_run_id,
                    "local_refresh_status": "failed",
                    "publication_status": "deferred",
                    "publication_reason": str(exc),
                },
                ensure_ascii=False,
            )
        )
        return 2
    print(json.dumps(result, ensure_ascii=False))
    failed = (
        result.get("local_refresh_status") == "failed"
        or result.get("chapter_closure_status") == "knowledge_refresh_failed"
        or result.get("publication_status") == "failed"
    )
    return 2 if failed else 0


def cmd_run_mvg_acceptance(args: argparse.Namespace) -> int:
    """Plan or run isolated MVG integration evidence."""

    from run_mvg_acceptance import main as run_mvg_main

    return run_mvg_main(build_run_mvg_acceptance_cmd(args)[3:])


_DIRECT_WORKFLOW_HANDLERS: tuple[Callable[[argparse.Namespace], int], ...] = (
    cmd_init_knowledge_catalog,
    cmd_generate_knowledge_links,
    cmd_chapter6_knowledge,
    cmd_publish_chapter6_semantics,
    cmd_run_chapter3_guarded,
    cmd_run_chapter5_guarded,
    cmd_refresh_knowledge,
    cmd_run_mvg_acceptance,
)


def bind_workflow_handlers(cli_mod: Any) -> dict[str, Callable[[argparse.Namespace], int]]:
    """Bind workflow/knowledge handlers to the live dev_cli module instance."""

    bound = {
        name: _make_builder_handler(name, builder, doc, cli_mod)
        for name, builder, doc in _BUILDER_DISPATCH_SPECS
    }
    for fn in _DIRECT_WORKFLOW_HANDLERS:
        bound[fn.__name__] = fn
    return bound
