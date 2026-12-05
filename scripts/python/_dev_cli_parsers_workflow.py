#!/usr/bin/env python3
"""Workflow, planning, Chapter 7, prototype, and knowledge subparsers for dev_cli."""

from __future__ import annotations

import argparse
from typing import Any

from _dev_cli_parsers_planning import register_planning_parsers


def _register_scaffold_parsers(sub: Any, cli_mod: Any) -> None:
    p_ep = sub.add_parser("new-execution-plan", help="create an execution plan scaffold")
    p_ep.add_argument("--title", required=True)
    p_ep.add_argument("--status", default="active", choices=["active", "paused", "done", "blocked"])
    p_ep.add_argument("--goal", default="TODO: describe goal")
    p_ep.add_argument("--scope", default="TODO: define scope")
    p_ep.add_argument("--current-step", default="TODO: define current step")
    p_ep.add_argument("--stop-loss", default="TODO: define stop-loss boundary")
    p_ep.add_argument("--next-action", default="TODO: define next action")
    p_ep.add_argument("--exit-criteria", default="TODO: define exit criteria")
    p_ep.add_argument("--adr", action="append", default=[])
    p_ep.add_argument("--decision-log", action="append", default=[])
    p_ep.add_argument("--task-id", default="")
    p_ep.add_argument("--run-id", default="")
    p_ep.add_argument("--latest-json", default="")
    p_ep.add_argument("--output", default="")
    p_ep.set_defaults(func=cli_mod.cmd_new_execution_plan)

    p_dl = sub.add_parser("new-decision-log", help="create a decision log scaffold")
    p_dl.add_argument("--title", required=True)
    p_dl.add_argument("--status", default="proposed", choices=["proposed", "accepted", "superseded"])
    p_dl.add_argument("--why-now", default="TODO: explain why now")
    p_dl.add_argument("--context", default="TODO: capture context")
    p_dl.add_argument("--decision", default="TODO: record decision")
    p_dl.add_argument("--consequences", default="TODO: describe consequences")
    p_dl.add_argument("--recovery-impact", default="TODO: describe recovery impact")
    p_dl.add_argument("--validation", default="TODO: describe validation")
    p_dl.add_argument("--supersedes", default="none")
    p_dl.add_argument("--superseded-by", default="none")
    p_dl.add_argument("--adr", action="append", default=[])
    p_dl.add_argument("--execution-plan", action="append", default=[])
    p_dl.add_argument("--task-id", default="")
    p_dl.add_argument("--run-id", default="")
    p_dl.add_argument("--latest-json", default="")
    p_dl.add_argument("--output", default="")
    p_dl.set_defaults(func=cli_mod.cmd_new_decision_log)


def _register_recovery_and_ch6_parsers(sub: Any, cli_mod: Any) -> None:
    p_rt = sub.add_parser(
        "resume-task",
        help="revalidate live B-route InputSet/readiness/eligibility and build a task-scoped recovery summary (--recommendation-only is strictly zero-write)",
    )
    p_rt.add_argument("--repo-root", default=".")
    p_rt.add_argument("--task-id", default="")
    p_rt.add_argument("--run-id", default="")
    p_rt.add_argument("--latest", default="")
    p_rt.add_argument("--out-json", default="")
    p_rt.add_argument("--out-md", default="")
    p_rt.add_argument("--recommendation-only", action="store_true", help="strictly read-only zero-write compact recommendation")
    p_rt.add_argument("--recommendation-format", default="", choices=["", "kv", "json"])
    p_rt.set_defaults(func=cli_mod.cmd_resume_task)

    p_ir = sub.add_parser(
        "inspect-run",
        help="inspect the latest local harness run with read-only live B-route recovery validation (--recommendation-only is strictly zero-write)",
    )
    p_ir.add_argument("--repo-root", default=".")
    p_ir.add_argument("--latest", default="")
    p_ir.add_argument("--kind", default="", choices=["", "pipeline", "local-hard-checks"])
    p_ir.add_argument("--task-id", default="")
    p_ir.add_argument("--run-id", default="")
    p_ir.add_argument("--out-json", default="")
    p_ir.add_argument("--recommendation-only", action="store_true", help="strictly read-only zero-write compact recommendation")
    p_ir.add_argument("--recommendation-format", default="", choices=["", "kv", "json"])
    p_ir.set_defaults(func=cli_mod.cmd_inspect_run)

    p_c6 = sub.add_parser(
        "chapter6-route",
        help="revalidate live B-route InputSet/readiness/obligations/eligibility and route Chapter 6 recovery (--recommendation-only is strictly zero-write)",
    )
    p_c6.add_argument("--repo-root", default=".")
    p_c6.add_argument("--task-id", default="")
    p_c6.add_argument("--run-id", default="")
    p_c6.add_argument("--latest", default="")
    p_c6.add_argument("--record-residual", action="store_true", help="record deferrable findings to docs/technical-debt.md (suppressed with --recommendation-only)")
    p_c6.add_argument("--out-json", default="")
    p_c6.add_argument("--out-md", default="")
    p_c6.add_argument("--recommendation-only", action="store_true", help="strictly read-only zero-write compact route")
    p_c6.add_argument("--recommendation-format", default="", choices=["", "kv", "json"])
    p_c6.set_defaults(func=cli_mod.cmd_chapter6_route)

    p_ch6 = sub.add_parser(
        "run-single-task-chapter6",
        help="run the Chapter 6 single-task orchestrator with profile-aware defaults",
    )
    p_ch6.add_argument("--task-id", required=True)
    p_ch6.add_argument("--godot-bin", default="")
    p_ch6.add_argument("--delivery-profile", default="")
    p_ch6.add_argument("--security-profile", default="")
    p_ch6.add_argument("--fix-through", default="", choices=["", "P0", "P1", "P2", "P3"])
    p_ch6.add_argument("--out-dir", default="")
    p_ch6.add_argument("--frozen-context", default="")
    p_ch6.add_argument("--impact-report", default="")
    p_ch6.add_argument("--revision", default="")
    p_ch6.add_argument("--binding-evidence", default="")
    p_ch6.add_argument("--milestone-handoff", default="")
    p_ch6.add_argument("--milestone-regression-summary", default="")
    p_ch6.add_argument("--execution-plan-signal", action="append", default=[])
    p_ch6.add_argument("--self-check", action="store_true")
    p_ch6.set_defaults(func=cli_mod.cmd_run_single_task_chapter6)


def _register_chapter7_parsers(sub: Any, cli_mod: Any) -> None:
    p_ch7 = sub.add_parser(
        "run-chapter7-ui-wiring",
        help="run the Chapter 7 UI wiring orchestrator with task-triplet collection, GDD validation, and gate-ready outputs",
    )
    p_ch7.add_argument("--repo-root", default=".")
    p_ch7.add_argument("--delivery-profile", default="")
    p_ch7.add_argument("--tasks-json-path", default="")
    p_ch7.add_argument("--tasks-back-path", default="")
    p_ch7.add_argument("--tasks-gameplay-path", default="")
    p_ch7.add_argument("--overlay-root-path", default="")
    p_ch7.add_argument("--ui-gdd-flow-path", default="")
    p_ch7.add_argument("--alignment-audit-path", default="")
    p_ch7.add_argument("--wiring-audit-path", default="")
    p_ch7.add_argument("--chapter7-profile-path", default="")
    p_ch7.add_argument("--repo-label", default="")
    p_ch7.add_argument("--back-story-id", default="")
    p_ch7.add_argument("--gameplay-story-id", default="")
    p_ch7.add_argument("--write-doc", action="store_true")
    p_ch7.add_argument("--create-tasks", action="store_true")
    p_ch7.add_argument("--slice", action="append", default=[])
    p_ch7.add_argument("--flow-id", default="")
    p_ch7.add_argument("--out-json", default="")
    p_ch7.add_argument("--self-check", action="store_true")
    p_ch7.set_defaults(func=cli_mod.cmd_run_chapter7_ui_wiring)

    p_ch7_apply = sub.add_parser(
        "apply-chapter7-status-patch",
        help="apply or dry-run a machine-readable Chapter 7 task-status patch contract",
    )
    p_ch7_apply.add_argument("--patch", required=True)
    p_ch7_apply.add_argument("--repo-root", default="")
    p_ch7_apply.add_argument("--dry-run", action="store_true")
    p_ch7_apply.add_argument("--out-json", default="")
    p_ch7_apply.add_argument("--self-check", action="store_true")
    p_ch7_apply.set_defaults(func=cli_mod.cmd_apply_chapter7_status_patch)

    p_ch7_gap = sub.add_parser(
        "run-chapter7-backlog-gap",
        help="analyze design/epics vs task triplet before creating new Chapter 7 tasks",
    )
    p_ch7_gap.add_argument("--repo-root", default=".")
    p_ch7_gap.add_argument("--delivery-profile", default="")
    p_ch7_gap.add_argument("--tasks-json-path", default="")
    p_ch7_gap.add_argument("--tasks-back-path", default="")
    p_ch7_gap.add_argument("--tasks-gameplay-path", default="")
    p_ch7_gap.add_argument("--design-doc-path", required=True)
    p_ch7_gap.add_argument("--epics-doc-path", required=True)
    p_ch7_gap.add_argument("--duplicate-audit-path", required=True)
    p_ch7_gap.add_argument("--slice", action="append", default=[])
    p_ch7_gap.add_argument("--flow-id", default="")
    p_ch7_gap.add_argument("--chapter7-profile-path", default="")
    p_ch7_gap.add_argument("--ui-evidence", default="")
    p_ch7_gap.add_argument("--out-json", default="")
    p_ch7_gap.add_argument("--self-check", action="store_true")
    p_ch7_gap.set_defaults(func=cli_mod.cmd_run_chapter7_backlog_gap)


def _register_prototype_parsers(sub: Any, cli_mod: Any) -> None:
    p_proto = sub.add_parser(
        "run-prototype-tdd",
        help="run a lightweight prototype-lane TDD loop without entering the formal task pipeline",
    )
    p_proto.add_argument("--slug", required=True)
    p_proto.add_argument("--stage", default="red", choices=["red", "green", "refactor"])
    p_proto.add_argument("--expect", default="auto", choices=["auto", "fail", "pass"])
    p_proto.add_argument("--prototype-dir", default="docs/prototypes")
    p_proto.add_argument("--record-path", default="")
    p_proto.add_argument("--skip-record", action="store_true")
    p_proto.add_argument("--owner", default="operator")
    p_proto.add_argument("--related-task-id", action="append", default=[])
    p_proto.add_argument("--hypothesis", default="TODO: describe the prototype hypothesis.")
    p_proto.add_argument("--core-player-fantasy", default="TODO: describe what the player should feel or understand in the first minute.")
    p_proto.add_argument("--minimum-playable-loop", default="TODO: describe the smallest end-to-end loop the player must complete.")
    p_proto.add_argument("--game-feature", default="TODO: describe the gameplay uniqueness.")
    p_proto.add_argument("--core-gameplay-loop", default="TODO: describe the repeated gameplay loop.")
    p_proto.add_argument("--win-fail-conditions", default="TODO: define win and fail conditions.")
    p_proto.add_argument("--game-type-specific-game-type", default="")
    p_proto.add_argument("--game-type-specific-guide-path", default="")
    p_proto.add_argument("--game-type-specific-section", action="append", default=[])
    p_proto.add_argument("--scope-in", action="append", default=[])
    p_proto.add_argument("--scope-out", action="append", default=[])
    p_proto.add_argument("--success-criteria", action="append", default=[])
    p_proto.add_argument("--evidence", action="append", default=[])
    p_proto.add_argument("--next-step", default="Decide discard | archive | promote after the prototype result is clear.")
    p_proto.add_argument("--create-record-only", action="store_true")
    p_proto.add_argument("--dotnet-target", action="append", default=[])
    p_proto.add_argument("--filter", default="")
    p_proto.add_argument("--configuration", default="Debug")
    p_proto.add_argument("--godot-bin", default="")
    p_proto.add_argument("--gdunit-path", action="append", default=[])
    p_proto.add_argument("--timeout-sec", type=int, default=300)
    p_proto.add_argument("--out-dir", default="")
    p_proto.set_defaults(func=cli_mod.cmd_run_prototype_tdd)

    p_proto_scene = sub.add_parser(
        "create-prototype-scene",
        help="create a minimal Godot prototype scene scaffold under Game.Godot/Prototypes",
    )
    p_proto_scene.add_argument("--slug", required=True)
    p_proto_scene.add_argument("--scene-root", default="Node2D")
    p_proto_scene.add_argument("--prototype-root", default="Game.Godot/Prototypes")
    p_proto_scene.set_defaults(func=cli_mod.cmd_create_prototype_scene)

    p_proto_workflow = sub.add_parser(
        "run-prototype-workflow",
        help="run the top-level prototype workflow router before promoting exploratory work into formal delivery",
    )
    p_proto_workflow.add_argument("--prototype-file", default="")
    p_proto_workflow.add_argument("--set", action="append", default=[])
    p_proto_workflow.add_argument("--confirm", action="store_true")
    p_proto_workflow.add_argument("--godot-bin", default="")
    p_proto_workflow.add_argument("--stop-after-day", type=int, default=5, choices=[1, 2, 3, 4, 5])
    p_proto_workflow.add_argument("--resume-active", default="")
    p_proto_workflow.add_argument("--score-engine", default="deterministic", choices=["deterministic", "codex", "hybrid"])
    p_proto_workflow.add_argument("--score-timeout-sec", type=int, default=180)
    p_proto_workflow.add_argument("--self-check", action="store_true")
    p_proto_workflow.set_defaults(func=cli_mod.cmd_run_prototype_workflow)


def _register_project_health_and_knowledge_parsers(sub: Any, cli_mod: Any) -> None:
    p_stage = sub.add_parser("detect-project-stage", help="detect repo stage and refresh project-health artifacts")
    p_stage.add_argument("--repo-root", default=".")
    p_stage.set_defaults(func=cli_mod.cmd_detect_project_stage)

    p_doctor = sub.add_parser("doctor-project", help="run project doctor checks and refresh project-health artifacts")
    p_doctor.add_argument("--repo-root", default=".")
    p_doctor.set_defaults(func=cli_mod.cmd_doctor_project)

    p_boundaries = sub.add_parser(
        "check-directory-boundaries",
        help="run deterministic directory responsibility boundary checks and refresh project-health artifacts",
    )
    p_boundaries.add_argument("--repo-root", default=".")
    p_boundaries.set_defaults(func=cli_mod.cmd_check_directory_boundaries)

    p_scan = sub.add_parser("project-health-scan", help="run all project-health checks and refresh dashboard")
    p_scan.add_argument("--repo-root", default=".")
    p_scan.add_argument("--serve", action="store_true")
    p_scan.add_argument("--port", type=int, default=0)
    p_scan.set_defaults(func=cli_mod.cmd_project_health_scan)

    p_srv = sub.add_parser("serve-project-health", help="serve local project-health dashboard on 127.0.0.1")
    p_srv.add_argument("--repo-root", default=".")
    p_srv.add_argument("--port", type=int, default=0)
    p_srv.set_defaults(func=cli_mod.cmd_serve_project_health)

    p_knowledge = sub.add_parser("init-knowledge-catalog", help="initialize docs/knowledge project resource catalog")
    p_knowledge.add_argument("--repo-root", default=".")
    p_knowledge.add_argument("--force", action="store_true")
    p_knowledge.add_argument("--validate", action="store_true")
    p_knowledge.set_defaults(func=cli_mod.cmd_init_knowledge_catalog)

    p_links = sub.add_parser("generate-knowledge-links", help="generate Chapter 6 resource links from latest scan")
    p_links.add_argument("--repo-root", default=".")
    p_links.add_argument("--task-id", action="append", dest="task_ids")
    p_links.add_argument("--write-task-refs", action="store_true")
    p_links.set_defaults(func=cli_mod.cmd_generate_knowledge_links)

    p_c6k = sub.add_parser("chapter6-knowledge", help="run Chapter 6 resource knowledge capture stage")
    p_c6k.add_argument("--repo-root", default=".")
    p_c6k.add_argument("--task-id", required=True)
    p_c6k.add_argument("--write-task-refs", action="store_true")
    p_c6k.add_argument("--semantic", action="store_true")
    p_c6k.add_argument("--llm-backend", default="codex-cli")
    p_c6k.add_argument("--allow-paid-api", action="store_true", help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)")
    p_c6k.set_defaults(func=cli_mod.cmd_chapter6_knowledge)

    p_semantic_publish = sub.add_parser(
        "publish-chapter6-semantics",
        help="Preview or explicitly publish reviewed task-local semantic notes",
    )
    p_semantic_publish.add_argument("--repo-root", default=".")
    p_semantic_publish.add_argument("--task-id", required=True)
    p_semantic_publish.add_argument("--candidate-sha256", required=True)
    p_semantic_publish.add_argument("--reviewed-by", required=True)
    p_semantic_publish.add_argument("--review-note", required=True)
    p_semantic_publish.add_argument("--confirm", action="store_true")
    p_semantic_publish.set_defaults(func=cli_mod.cmd_publish_chapter6_semantics)


def _register_guarded_and_mvg_parsers(sub: Any, cli_mod: Any) -> None:
    p_ch3_guard = sub.add_parser(
        "run-chapter3-guarded",
        help="run a scripted Chapter 3 command with guaranteed start/end Attempt Preview refresh",
    )
    p_ch3_guard.add_argument("--repo-root", default=".")
    p_ch3_guard.add_argument("--trigger-run-id", required=True)
    p_ch3_guard.add_argument("--triplet-status-on-success", choices=["passed", "blocked", "unknown"], default="unknown")
    p_ch3_guard.add_argument("--write-planning-artifacts", action="store_true")
    p_ch3_guard.add_argument("--publish-if-eligible", action="store_true")
    p_ch3_guard.add_argument("command", nargs=argparse.REMAINDER)
    p_ch3_guard.set_defaults(func=cli_mod.cmd_run_chapter3_guarded)

    p_ch5_guard = sub.add_parser(
        "run-chapter5-guarded",
        help="run a scripted Chapter 5 command with guaranteed start/end Attempt Preview refresh",
    )
    p_ch5_guard.add_argument("--repo-root", default=".")
    p_ch5_guard.add_argument("--trigger-run-id", required=True)
    p_ch5_guard.add_argument("--write-planning-artifacts", action="store_true")
    p_ch5_guard.add_argument("--publish-if-eligible", action="store_true")
    p_ch5_guard.add_argument("command", nargs=argparse.REMAINDER)
    p_ch5_guard.set_defaults(func=cli_mod.cmd_run_chapter5_guarded)

    p_refresh = sub.add_parser(
        "refresh-knowledge",
        help="refresh a registered Chapter 3/5 topology attempt and optional stable/publication state",
    )
    p_refresh.add_argument("--repo-root", default=".")
    p_refresh.add_argument("--source", choices=["chapter3", "chapter5"], required=True)
    p_refresh.add_argument("--trigger-run-id", required=True)
    p_refresh.add_argument("--begin-run", action="store_true", help="record a Chapter 3/5 run-start attempt before expensive/model-backed work")
    p_refresh.add_argument("--refresh-local", action="store_true")
    p_refresh.add_argument("--write-planning-artifacts", action="store_true")
    p_refresh.add_argument("--publish-if-eligible", action="store_true")
    p_refresh.add_argument("--triplet-status", choices=["passed", "blocked", "unknown"], default="unknown")
    p_refresh.add_argument("--source-manifest", default="logs/ci/task-generation/source-manifest.v1.json")
    p_refresh.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    p_refresh.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    p_refresh.add_argument("--capabilities", default="logs/ci/task-generation/capabilities.v1.json")
    p_refresh.add_argument("--edges", default="logs/ci/task-generation/topology-edges.v1.json")
    p_refresh.add_argument("--candidates", default="logs/ci/task-generation/task-candidates.enriched.json")
    p_refresh.add_argument("--report", default="logs/ci/task-generation/semantic-conservation-report.json")
    p_refresh.add_argument("--coverage", default="logs/ci/task-generation/coverage-report.json")
    p_refresh.add_argument("--triplet-attestation", default="logs/ci/task-generation/triplet-baseline-attestation.json")
    p_refresh.add_argument("--reconciliation", default="logs/ci/chapter5/reconciliation/latest.json")
    p_refresh.add_argument("--readiness", default="logs/ci/chapter5/readiness/latest.json")
    p_refresh.set_defaults(func=cli_mod.cmd_refresh_knowledge)

    from run_mvg_acceptance import register_arguments

    p_mvg = sub.add_parser("run-mvg-acceptance", help="Plan or run isolated MVG integration evidence")
    register_arguments(p_mvg)
    p_mvg.set_defaults(func=cli_mod.cmd_run_mvg_acceptance)


def register_workflow_parsers(sub: Any, cli_mod: Any) -> None:
    """Register workflow, planning, Chapter 7, prototype, and knowledge subparsers."""

    _register_scaffold_parsers(sub, cli_mod)
    _register_recovery_and_ch6_parsers(sub, cli_mod)
    register_planning_parsers(sub, cli_mod)
    _register_chapter7_parsers(sub, cli_mod)
    _register_prototype_parsers(sub, cli_mod)
    _register_project_health_and_knowledge_parsers(sub, cli_mod)
    _register_guarded_and_mvg_parsers(sub, cli_mod)
