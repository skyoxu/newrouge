#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Run grouped hard/soft gates for local and CI usage.

Modes:
- hard: fail on any gate failure
- soft: do not fail by default (unless --strict-soft)
- all : run hard then soft
- b-route-runtime: run only offline B-route execution and recovery controls

Outputs:
- logs/ci/<YYYY-MM-DD>/gate-bundle/runs/<run-id>/<mode>/summary.json
- logs/ci/<YYYY-MM-DD>/gate-bundle/runs/<run-id>/<mode>/<gate>.log
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from _delivery_profile import known_delivery_profiles, profile_gate_bundle_defaults, resolve_delivery_profile
except ImportError:
    _SC_DIR = Path(__file__).resolve().parents[1] / "sc"
    if str(_SC_DIR) not in sys.path:
        sys.path.insert(0, str(_SC_DIR))
    from _delivery_profile import known_delivery_profiles, profile_gate_bundle_defaults, resolve_delivery_profile

try:
    from gate_bundle_retention import prune_gate_bundle_runs
except ImportError:
    from scripts.python.gate_bundle_retention import prune_gate_bundle_runs


TASK_FILE_DEPENDENT_GATES = {
    "overlay_task_drift",
    "task_contract_refs_gate",
    "obligations_reuse_regression",
    "task_contract_test_matrix",
    "acceptance_stability_template",
    "check_tasks_all_refs_warning_budget",
    "llm_align_acceptance_self_check",
    "chapter7_ui_wiring_gate",
}

CONTRACT_INTERFACES_DIR = Path("Game.Core/Contracts/Interfaces")
PRD_GDD_CONSISTENCY_CONFIG = Path("scripts/python/config/prd-gdd-consistency-rules.json")
DELIVERY_PROFILE_CHOICES = tuple(sorted(known_delivery_profiles()))

# One maintained selector set for the hard bundle and the dedicated Windows PR job.
# These tests use local synthetic protocols and never invoke a provider.
B_ROUTE_RUNTIME_DETERMINISTIC_TESTS = (
    "scripts.python.tests.test_b_route_planning_runtime.RuntimeTests",
    "scripts.python.tests.test_b_route_planning_runtime.ProtocolBindingTests",
    "scripts.python.tests.test_b_route_planning_runtime.CheckpointProtocolReplayTests",
    "scripts.python.tests.test_b_route_planning_runtime.ReviewFixTests",
    "scripts.python.tests.test_b_route_planning_runtime.CompleteWireTests",
    "scripts.python.tests.test_b_route_planning_runtime.CompactWireTests",
    "scripts.python.tests.test_b_route_planning_runtime.TimeAndDeadlineFixTests",
    "scripts.python.tests.test_b_route_compact_v2_coordinator",
    "scripts.python.tests.test_b_route_compact_literal",
    "scripts.python.tests.test_b_route_compact_literal_v3",
    "scripts.python.tests.test_b_route_tuplecompact_v2",
    "scripts.python.tests.test_b_route_input_compact_runtime",
    "scripts.python.tests.test_b_route_source_audit",
    "scripts.python.tests.test_b_route_audit_partial_reuse",
    "scripts.python.tests.test_b_route_audit_recovery",
    "scripts.python.tests.test_b_route_review_source_policy",
    "scripts.python.tests.test_b_route_story25_review_hardening",
    "scripts.python.tests.test_b_route_selector_recovery",
    "scripts.python.tests.test_b_route_execution_transition",
    "scripts.python.tests.test_b_route_story25_resource_pipeline",
    "scripts.python.tests.test_b_route_story25_metadata_publication",
    "scripts.python.tests.test_b_route_story25_host_cleanup",
    "scripts.python.tests.test_b_route_story25_host_fault_guard",
    "scripts.python.tests.test_b_route_story25_compatibility",
    "scripts.python.tests.test_b_route_loop3_resources",
    "scripts.python.tests.test_b_route_loop3_host_cleanup",
    "scripts.python.tests.test_b_route_issue_accounts",
    "scripts.python.tests.test_b_route_loop3_runtime",
    "scripts.python.tests.test_b_route_loop4_runtime",
    "scripts.python.tests.test_b_route_loop5_runtime",
    "scripts.python.tests.test_b_route_provider_schema",
    "scripts.python.tests.test_b_route_indexed_review",
    "scripts.python.tests.test_b_route_review_schema_delivery",
    "scripts.python.tests.test_b_route_review_recovery",
    "scripts.python.tests.test_b_route_partial_generation_recovery",
    "scripts.python.tests.test_b_route_input_path_recovery",
    "scripts.python.tests.test_b_route_input_path_runtime",
    "scripts.python.tests.test_b_route_synthesis_recovery",
    "scripts.python.tests.test_b_route_mvg_recovery_prepare",
    "scripts.python.tests.test_b_route_mvg_synthesis_recovery",
    "scripts.python.tests.test_b_route_mvg_recovery_wiring",
    "scripts.python.tests.test_b_route_worker_recovery",
    "scripts.python.tests.test_b_route_recovery_funding",
    "scripts.python.tests.test_mvg_capability_worker",
    "scripts.python.tests.test_mvg_capability_recovery",
    "scripts.python.tests.test_mvg_recovery_fixthrough",
    "scripts.python.tests.test_mvg_global_audit.GlobalAuditTests.test_public_cli_and_builder_preserve_exact_run_artifact_and_hash",
    "scripts.python.tests.test_mvg_global_audit.GlobalAuditTests.test_unresolved_resolution_cannot_become_admitted",
    "scripts.python.tests.test_mvg_global_audit.GlobalAuditTests.test_audit_recomputes_completion_and_source_gap_verdict",
    "scripts.python.tests.test_mvg_global_audit_boundaries",
    "scripts.python.tests.test_b_route_source_epoch",
    "scripts.python.tests.test_b_route_source_epoch_v2",
    "scripts.python.tests.test_b_route_source_epoch_scope",
    "scripts.python.tests.test_b_route_mvg_source_epoch",
    "scripts.python.tests.test_b_route_selector_source_epoch",
    "scripts.python.tests.test_b_route_execution_transition_ordering",
    "scripts.python.tests.test_codex_isolated_model_runner",
    "scripts.python.tests.test_capability_input_integrity",
    "scripts.python.tests.test_b_route_inventory",
    "scripts.python.tests.test_b_route_codec",
    "scripts.python.tests.test_b_route_records",
    "scripts.python.tests.test_b_route_protection",
    "scripts.python.tests.test_b_route_preflight",
    "scripts.python.tests.test_b_route_runtime_ci",
    "scripts.python.tests.test_b_route_completed_reuse",
    "scripts.python.tests.test_b_route_commit",
    "scripts.python.tests.test_b_route_commit_e1",
    "scripts.python.tests.test_b_route_commit_projection",
    "scripts.python.tests.test_b_route_commit_images",
    "scripts.python.tests.test_b_route_initial_legacy",
    "scripts.python.tests.test_b_route_qualified_historical_v3",
    "scripts.python.tests.test_b_route_published_history",
    "scripts.python.tests.test_b_route_qualified_render_retention_v2",
    "scripts.python.tests.test_b_route_commit_recovery",
    "scripts.python.tests.test_b_route_compensation",
    "scripts.python.tests.test_b_route_compensation_partition",
    "scripts.python.tests.test_b_route_compensation_segments",
    "scripts.python.tests.test_b_route_compensation_segmented_execution",
    "scripts.python.tests.test_b_route_compensation_review_repair",
    "scripts.python.tests.test_b_route_compensation_multiview_owner",
    "scripts.python.tests.test_b_route_compensation_multiview_transport_v2",
    "scripts.python.tests.test_b_route_segmented_candidates",
    "scripts.python.tests.test_b_route_segmented_journal",
    "scripts.python.tests.test_b_route_segmented_fiscal_prefix",
    "scripts.python.tests.test_b_route_segmented_plan",
    "scripts.python.tests.test_b_route_segmented_requests",
    "scripts.python.tests.test_b_route_segmented_response_wire",
    "scripts.python.tests.test_b_route_segmented_runtime",
    "scripts.python.tests.test_b_route_segmented_workflow",
    "scripts.python.tests.test_plan_segmented",
    "scripts.python.tests.test_codex_app_server_stdio",
    "scripts.python.tests.test_b_route_gemini_isolated_runner",
    "scripts.python.tests.test_b_route_3b_70k_segmented",
    "scripts.python.tests.test_b_route_planning_input",
    "scripts.python.tests.test_b_route_candidate",
    "scripts.python.tests.test_b_route_adoption",
    "scripts.python.tests.test_b_route_adoption_cli",
    "scripts.python.tests.test_b_route_adoption_concurrency",
    "scripts.python.tests.test_b_route_adoption_journal",
    "scripts.python.tests.test_b_route_adoption_projection",
    "scripts.python.tests.test_b_route_adoption_r10_capture",
    "scripts.python.tests.test_b_route_adoption_r10_reader",
    "scripts.python.tests.test_b_route_adoption_r19_reader",
    "scripts.python.tests.test_b_route_adoption_review",
    "scripts.python.tests.test_b_route_operation_leases",
    "scripts.python.tests.test_b_route_operation_scope",
    "scripts.python.tests.test_b_route_public_context",
    "scripts.python.tests.test_b_route_qualified_public_context",
    "scripts.python.tests.test_b_route_task_preview",
    "scripts.python.tests.test_b_route_task_compilation",
    "scripts.python.tests.test_b_route_task_resolver",
    "scripts.python.tests.test_b_route_chapter4_binding",
    "scripts.python.tests.test_b_route_input_set",
    "scripts.python.tests.test_b_route_stage5_obligations",
    "scripts.python.tests.test_b_route_chapter5_readiness",
    "scripts.python.tests.test_b_route_chapter6_gate",
    "scripts.python.tests.test_b_route_chapter6_recovery",
    "scripts.python.tests.test_b_route_defect_routing",
    "scripts.python.tests.test_b_route_chapter7_slice",
    "scripts.python.tests.test_b_route_entrypoint_parity",
    "scripts.python.tests.test_b_route_impact_closure",
    "scripts.python.tests.test_b_route_verification_scope",
    "scripts.python.tests.test_b_route_scope_runner",
    "scripts.python.tests.test_b_route_evidence_reuse",
    "scripts.python.tests.test_b_route_completion_verdict",
    "scripts.python.tests.test_b_route_knowledge_projection",
    "scripts.python.tests.test_b_route_planning_page",
    "scripts.python.tests.test_b_route_observability",
    "scripts.python.tests.test_b_route_consumer_alignment",
    "scripts.python.tests.test_b_route_e2e_fault_matrix",
    "scripts.python.tests.test_b_route_reward_scope_inventory",
    "scripts.python.tests.test_b_route_reward_no_task_adoption",
    "scripts.python.tests.test_b_route_reward_incremental_binding",
    "scripts.python.tests.test_b_route_reward_core_commands",
    "scripts.python.tests.test_b_route_reward_thin_adapter",
    "scripts.python.tests.test_b_route_reward_continue_recovery",
    "scripts.python.tests.test_b_route_reward_dual_path_evidence",
    "scripts.python.tests.test_b_route_default_switch",
    "scripts.python.tests.test_b_route_a_exit_gate",
    "scripts.python.tests.test_b_route_a_revocation",
    "scripts.python.tests.test_b_route_migration_closeout",
    "scripts.python.tests.test_b_route_performance_optimizations",
    "scripts.python.tests.test_b_route_perf_selection",
    "scripts.python.tests.test_b_route_perf_stage5",
    "scripts.python.tests.test_b_route_perf_stage6b",
    "scripts.python.tests.test_topology_frontend",
    "scripts.python.tests.test_milestone_incremental_workflow",
    "scripts.python.tests.test_milestone_authority_regression",
    "scripts.python.tests.test_milestone_incremental_hotfixes",
    "scripts.python.tests.test_milestone_two_stage_integration",
    "scripts.python.tests.test_mvg_acceptance",
    "scripts.python.tests.test_chapter7_backlog_gap",
    "scripts.python.tests.test_inherited_pipe_cleanup",
    "scripts.python.tests.test_planning_main_audit_fixes.PlanningMainAuditFixesTests.test_interrupted_runner_terminates_and_reaps_real_child",
)


def _b_route_runtime_gate() -> dict[str, Any]:
    # CI supplies a job-private interpreter; other hard commands keep their
    # original launcher. Local invocations retain the current interpreter.
    python = os.environ.get("BR_PYTHON") or sys.executable
    return {
        "name": "b_route_runtime_deterministic",
        "cmd": [python, "-B", "-m", "unittest",
                *B_ROUTE_RUNTIME_DETERMINISTIC_TESTS, "-v"],
    }


def _configure_console_streams() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            continue


def _safe_print(text: str, *, end: str = "\n") -> None:
    try:
        print(text, end=end)
        return
    except UnicodeEncodeError:
        pass

    stream = getattr(sys, "stdout", None)
    encoding = getattr(stream, "encoding", None) or "utf-8"
    rendered = text.encode(encoding, errors="replace").decode(encoding, errors="replace")
    print(rendered, end=end)


def _existing_task_files(task_files: list[str], repo_root: Path) -> list[str]:
    existing: list[str] = []
    for item in task_files:
        candidate = (repo_root / str(item)).resolve()
        if candidate.exists() and candidate.is_file():
            existing.append(str(item))
    return existing


def _skip_reason_for_gate(name: str, *, repo_root: Path, task_files: list[str], mode: str = "") -> str | None:
    if name == "b_route_runtime_deterministic" and mode == "hard" and os.environ.get("BR_SKIP_B_ROUTE_IN_HARD", "").strip() == "1":
        return "delegated_to_b_route_hard_gate_matrix"
    existing_task_files = _existing_task_files(task_files, repo_root)
    if name in TASK_FILE_DEPENDENT_GATES and not existing_task_files:
        return "missing_task_files"
    if name == "contract_interface_docs" and not (repo_root / CONTRACT_INTERFACES_DIR).exists():
        return "missing_contract_interfaces_dir"
    if name == "prd_gdd_semantic_consistency" and not (repo_root / PRD_GDD_CONSISTENCY_CONFIG).exists():
        return "missing_prd_gdd_consistency_config"
    return None


def _today() -> str:
    return dt.date.today().strftime("%Y-%m-%d")


def _default_run_id() -> str:
    gh_run = os.getenv("GITHUB_RUN_ID", "").strip()
    gh_attempt = os.getenv("GITHUB_RUN_ATTEMPT", "").strip()
    if gh_run:
        return f"gh-{gh_run}" + (f"-a{gh_attempt}" if gh_attempt else "")

    ci_pipeline = os.getenv("CI_PIPELINE_ID", "").strip()
    if ci_pipeline:
        return f"ci-{ci_pipeline}"

    build_id = os.getenv("BUILD_BUILDID", "").strip()
    if build_id:
        return f"build-{build_id}"

    ts = dt.datetime.now(dt.timezone.utc).strftime("%H%M%S-%f")
    return f"local-{ts}-{os.getpid()}"


def _default_out_root(run_id: str) -> Path:
    return Path("logs") / "ci" / _today() / "gate-bundle" / "runs" / run_id


def resolve_gate_bundle_runtime(*, delivery_profile: str | None, task_links_max_warnings: int | None = None, stability_template_hard: bool = False) -> dict[str, Any]:
    resolved_delivery_profile = resolve_delivery_profile(delivery_profile)
    defaults = profile_gate_bundle_defaults(resolved_delivery_profile)
    resolved_task_links_max_warnings = task_links_max_warnings
    if resolved_task_links_max_warnings is None:
        resolved_task_links_max_warnings = int(defaults.get("task_links_max_warnings", -1) or -1)
    resolved_stability_template_hard = bool(stability_template_hard or defaults.get("stability_template_hard", False))
    return {
        "delivery_profile": resolved_delivery_profile,
        "task_links_max_warnings": int(resolved_task_links_max_warnings),
        "stability_template_hard": resolved_stability_template_hard,
    }


def _resolve_gate_command(name: str, cmd: list[str], out_dir: Path) -> list[str]:
    resolved = [str(x) for x in cmd]
    if name in {"backfill_semantic_review_tier", "validate_semantic_review_tier"}:
        summary_name = "backfill-semantic-review-tier-summary.json" if name == "backfill_semantic_review_tier" else "validate-semantic-review-tier-summary.json"
        if "--summary-path" not in resolved:
            resolved.extend(["--summary-path", str((out_dir / summary_name)).replace("\\", "/")])
    if name == "task_contract_test_matrix":
        out_json = str((out_dir / "task-contract-test-matrix.json")).replace("\\", "/")
        out_md = str((out_dir / "task-contract-test-matrix.md")).replace("\\", "/")
        if "--out-json" not in resolved:
            resolved.extend(["--out-json", out_json])
        if "--out-md" not in resolved:
            resolved.extend(["--out-md", out_md])
    if name == "check_tasks_all_refs_warning_budget":
        out_json = str((out_dir / "check-tasks-all-refs-summary.json")).replace("\\", "/")
        if "--summary-out" not in resolved:
            resolved.extend(["--summary-out", out_json])
    return resolved


def _run_command(cmd: list[str], log_path: Path, *, environment: dict[str, str] | None = None) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
        env=environment,
    )
    output = proc.stdout or ""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(output, encoding="utf-8")
    return proc.returncode, output


def _hard_gate_commands(task_files: list[str], task_links_max_warnings: int = -1) -> list[dict[str, Any]]:
    commands = [
        {
            "name": "docs_utf8_integrity",
            "cmd": [
                "py",
                "-3",
                "scripts/python/check_docs_utf8_integrity.py",
                "--roots",
                "docs",
                ".github",
                ".taskmaster",
                "AGENTS.md",
            ],
        },
        {
            "name": "prd_gdd_semantic_consistency",
            "cmd": ["py", "-3", "scripts/python/check_prd_gdd_semantic_consistency.py"],
        },
        {
            "name": "overlay_task_drift",
            "cmd": ["py", "-3", "scripts/python/remind_overlay_task_drift.py"],
        },
        {
            "name": "task_contract_refs_gate",
            "cmd": [
                "py",
                "-3",
                "scripts/python/check_task_contract_refs.py",
                "--task-files",
                *task_files,
            ],
        },
        {
            "name": "no_hardcoded_core_events",
            "cmd": ["py", "-3", "scripts/python/check_no_hardcoded_core_events.py"],
        },
        {
            "name": "forbid_mirror_path_refs",
            "cmd": ["py", "-3", "scripts/python/forbid_mirror_path_refs.py", "--root", "."],
        },
        {
            "name": "audit_tests_godot_mirror_git_tracking",
            "cmd": ["py", "-3", "scripts/python/audit_tests_godot_mirror_git_tracking.py", "--root", "."],
        },
        {
            "name": "validate_contracts",
            "cmd": ["py", "-3", "scripts/python/validate_contracts.py"],
        },
        {
            "name": "validate_recovery_docs",
            "cmd": ["py", "-3", "scripts/python/validate_recovery_docs.py"],
        },
        {
            "name": "check_domain_contracts",
            "cmd": ["py", "-3", "scripts/python/check_domain_contracts.py"],
        },
        {
            "name": "contract_interface_docs",
            "cmd": ["py", "-3", "scripts/python/check_contract_interface_docs.py"],
        },
        {
            "name": "check_test_naming",
            "cmd": [
                "py",
                "-3",
                "scripts/python/check_test_naming.py",
                "--style",
                "legacy",
            ],
        },
        {
            "name": "backfill_semantic_review_tier",
            "cmd": [
                "py",
                "-3",
                "scripts/python/backfill_semantic_review_tier.py",
            ],
        },
        {
            "name": "validate_semantic_review_tier",
            "cmd": [
                "py",
                "-3",
                "scripts/python/validate_semantic_review_tier.py",
            ],
        },
        {
            "name": "llm_obligations_self_check",
            "cmd": [
                "py",
                "-3",
                "scripts/sc/llm_extract_task_obligations.py",
                "--self-check",
            ],
        },
        {
            "name": "llm_align_acceptance_self_check",
            "cmd": [
                "py",
                "-3",
                "scripts/sc/llm_align_acceptance_semantics.py",
                "--self-check",
                "--strict-task-selection",
                "--garbled-gate",
                "off",
            ],
        },
        {
            "name": "llm_subtasks_coverage_self_check",
            "cmd": [
                "py",
                "-3",
                "scripts/sc/llm_check_subtasks_coverage.py",
                "--self-check",
            ],
        },
        {
            "name": "obligations_reuse_regression",
            "cmd": [
                "py",
                "-3",
                "scripts/python/check_obligations_reuse_regression.py",
                "--task-files",
                *task_files,
            ],
        },
        {
            "name": "obligations_unittest",
            "cmd": [
                "py",
                "-3",
                "-m",
                "unittest",
                "scripts.sc.tests.test_obligations_guard",
                "scripts.sc.tests.test_obligations_extract_helpers",
                "scripts.sc.tests.test_obligations_code_fingerprint",
                "scripts.sc.tests.test_obligations_output_contract",
                "scripts.sc.tests.test_obligations_cli_guards",
                "scripts.sc.tests.test_obligations_pipeline_order",
                "scripts.sc.tests.test_subtasks_coverage_cli_guards",
                "scripts.sc.tests.test_subtasks_coverage_schema",
                "scripts.sc.tests.test_subtasks_coverage_garbled_gate",
                "scripts.sc.tests.test_subtasks_coverage_selection_policy",
                "scripts.sc.tests.test_semantic_gate_all_contract",
                "scripts.sc.tests.test_semantic_gate_all_cli_guards",
                "scripts.sc.tests.test_fill_acceptance_refs_contract",
                "scripts.sc.tests.test_fill_acceptance_refs_cli_guards",
                "scripts.sc.tests.test_acceptance_task_requirements",
                "scripts.sc.tests.test_acceptance_verification_surface",
                "scripts.sc.tests.test_acceptance_classified_execution_gate",
                "scripts.python.tests.test_validate_acceptance_execution_evidence",
                "scripts.sc.tests.test_acceptance_steps_task_links_validate",
                "scripts.sc.tests.test_acceptance_check_runtime",
                "scripts.sc.tests.test_acceptance_check_cli_guards",
                "scripts.sc.tests.test_acceptance_testgen_red",
                "scripts.sc.tests.test_generate_tests_from_acceptance_refs",
                "scripts.sc.tests.test_sc_test_refs",
                "scripts.sc.tests.test_build_tdd_orchestration",
                "scripts.sc.tests.test_check_tdd_execution_plan",
                "scripts.sc.tests.test_review_technical_debt",
                "scripts.sc.tests.test_llm_review_prompt_shaping",
                "scripts.sc.tests.test_llm_review_runtime_budget",
                "scripts.sc.tests.test_llm_review_needs_fix_fast",
                "scripts.sc.tests.test_llm_review_backend_cli",
                "scripts.sc.tests.test_agent_to_agent_review",
                "scripts.sc.tests.test_agent_review_contract",
                "scripts.sc.tests.test_agent_review_policy",
                "scripts.sc.tests.test_llm_review_cli_guards",
                "scripts.sc.tests.test_migrate_task_optional_hints",
                "scripts.sc.tests.test_sync_task_overlay_refs",
                "scripts.sc.tests.test_local_hard_checks_harness",
                "scripts.sc.tests.test_run_review_pipeline_delivery_profile",
                "scripts.sc.tests.test_pipeline_sidecar_protocol",
                "scripts.python.tests.test_impact_analysis_index",
                "scripts.python.tests.test_impact_analysis_index_repository_smoke",
                "scripts.python.tests.test_analyze_impact_cli",
                "scripts.python.tests.test_impact_analyzer",
                "scripts.python.tests.test_run_single_task_chapter6_lane",
                "scripts.python.tests.test_chapter6_recovery_common",
                "scripts.python.tests.test_impact_analysis_handoff",
                "scripts.python.tests.test_resume_task",
                "scripts.python.tests.test_agent_context_routing",
                "scripts.python.tests.test_knowledge_control_plane",
                "scripts.python.tests.test_mvg_acceptance",
                "scripts.python.tests.test_cross_repo_migration",
                "scripts.python.tests.test_semantic_topology",
                "scripts.python.tests.test_semantic_topology_http",
                "scripts.python.tests.test_project_health_planning",
                "scripts.python.tests.test_project_health_planning_http",
                "scripts.python.tests.test_topology_frontend",
                "scripts.python.tests.test_chapter3_task_generation",
                "scripts.python.tests.test_chapter3_semantic_conservation",
                "scripts.python.tests.test_chapter5_semantic_reconciliation",
                "scripts.python.tests.test_capability_planning_contract",
                "scripts.python.tests.test_copilot_isolated_model_runner",
                "scripts.python.tests.test_openai_isolated_model_runner",
                "scripts.python.tests.test_mvg_planning_contract",
                "scripts.python.tests.test_mvg_capability_recovery",
                "scripts.python.tests.test_mvg_recovery_fixthrough",
                "scripts.python.tests.test_mvg_global_audit",
                "scripts.python.tests.test_mvg_global_audit_boundaries",
                "scripts.python.tests.test_mvg_recovery_review_integration",
                "scripts.python.tests.test_planning_audit_repair",
                "scripts.python.tests.test_planning_main_audit_fixes",
                "scripts.python.tests.test_planning_review_recovery",
                "scripts.python.tests.test_planning_acceptance_fixture",
                "scripts.python.tests.test_planning_dev_cli",
                "scripts.python.tests.test_chapter6_route",
                "scripts.python.tests.test_chapter7_ui_wiring",
                "scripts.python.tests.test_code_size_ratchet",
                "scripts.sc.tests.test_generate_knowledge_links",
                "scripts.sc.tests.test_godot_scene_graph",
                "scripts.sc.tests.test_project_health_navigation",
                "scripts.sc.tests.test_project_health_runtime_snapshot",
                "scripts.sc.tests.test_project_health_server",
                "scripts.sc.tests.test_chapter6_knowledge",
                "-v",
            ],
        },
        {
            "name": "semantic_topology_validate",
            "cmd": ["py", "-3", "scripts/python/validate_semantic_topology.py"],
        },
        {
            "name": "semantic_topology_worktree_validate",
            "cmd": ["py", "-3", "scripts/python/validate_semantic_topology.py", "--worktree"],
        },
        {
            "name": "check_gate_bundle_consistency",
            "cmd": ["py", "-3", "scripts/python/check_gate_bundle_consistency.py"],
        },
        {
            "name": "check_workflow_gate_enforcement",
            "cmd": ["py", "-3", "scripts/python/check_workflow_gate_enforcement.py"],
        },
        {
            "name": "code_size_ratchet",
            "cmd": ["py", "-3", "scripts/python/check_code_size_ratchet.py"],
        },
        {
            "name": "chapter7_ui_wiring_gate",
            "cmd": ["py", "-3", "scripts/python/validate_chapter7_ui_wiring.py"],
        },
    ]
    commands.append(_b_route_runtime_gate())
    if task_links_max_warnings >= 0:
        commands.append(
            {
                "name": "check_tasks_all_refs_warning_budget",
                "cmd": [
                    "py",
                    "-3",
                    "scripts/python/check_tasks_all_refs.py",
                    "--max-warnings",
                    str(task_links_max_warnings),
                ],
            }
        )
    return commands


def _acceptance_stability_gate(task_files: list[str]) -> dict[str, Any]:
    return {
        "name": "acceptance_stability_template",
        "cmd": [
            "py",
            "-3",
            "scripts/python/check_acceptance_stability_template.py",
            "--task-files",
            *task_files,
            "--targets-file",
            "scripts/python/config/acceptance-stability-targets.json",
        ],
    }


def _hard_gate_commands_with_options(
    task_files: list[str],
    stability_template_hard: bool,
    task_links_max_warnings: int = -1,
) -> list[dict[str, Any]]:
    commands = _hard_gate_commands(task_files, task_links_max_warnings)
    if stability_template_hard:
        commands.append(_acceptance_stability_gate(task_files))
    return commands


def _soft_gate_commands(task_files: list[str], stability_template_hard: bool) -> list[dict[str, Any]]:
    commands = [
        {
            "name": "task_contract_test_matrix",
            "cmd": [
                "py",
                "-3",
                "scripts/python/generate_task_contract_test_matrix.py",
                "--task-views",
                *task_files,
            ],
        },
    ]
    if not stability_template_hard:
        commands.append(_acceptance_stability_gate(task_files))
    return commands


def _append_github_step_summary(mode: str, summary: dict[str, Any], out_dir: Path) -> None:
    if mode != "soft":
        return

    step_summary = os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if not step_summary:
        return

    failed_gates = [g["name"] for g in summary.get("gates", []) if int(g.get("rc", 1)) != 0]
    lines = [
        "## Gate Bundle Soft Summary",
        f"- status: `{summary.get('status')}`",
        f"- failed: `{summary.get('failed')}/{summary.get('total')}`",
        f"- output: `{str((out_dir / 'summary.json')).replace('\\', '/')}`",
        f"- failed_gates: `{', '.join(failed_gates) if failed_gates else 'none'}`",
        "",
    ]

    step_path = Path(step_summary)
    step_path.parent.mkdir(parents=True, exist_ok=True)
    with step_path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def _run_group(
    mode: str,
    commands: list[dict[str, Any]],
    strict_soft: bool,
    out_dir: Path,
    run_id: str,
    repo_root: Path,
    task_files: list[str],
) -> tuple[int, dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)

    gate_results: list[dict[str, Any]] = []
    failed = 0

    for item in commands:
        name = str(item["name"])
        cmd = _resolve_gate_command(name, [str(x) for x in item["cmd"]], out_dir)
        log_path = out_dir / f"{name}.log"

        skip_reason = _skip_reason_for_gate(name, repo_root=repo_root, task_files=task_files, mode=mode)
        if skip_reason:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            skip_text = f"[gate-bundle] SKIP mode={mode} gate={name} reason={skip_reason}\n"
            log_path.write_text(skip_text, encoding="utf-8")
            _safe_print(skip_text, end="")
            gate_results.append({
                "name": name, "rc": 0, "command": cmd, "log": str(log_path).replace("\\", "/"),
                "skipped": True, "skip_reason": skip_reason,
            })
            continue

        _safe_print(f"[gate-bundle] START mode={mode} gate={name}")
        if name == "b_route_runtime_deterministic":
            environment = os.environ.copy()
            paths = [repo_root / "scripts/python", repo_root / "scripts/python/tests",
                     repo_root / "scripts/sc", repo_root]
            environment.update({
                "PYTHONPATH": os.pathsep.join(str(path) for path in paths),
                "PYTHONNOUSERSITE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "NEWROGUE_CODEX_REASONING_EFFORT": "high",
                "NEWROGUE_B_ROUTE_FIXTURE_REASONING_EFFORT": "high",
            })
            if environment.get("BR_TIKTOKEN_CACHE_DIR"):
                environment["TIKTOKEN_CACHE_DIR"] = environment["BR_TIKTOKEN_CACHE_DIR"]
            if environment.get("BR_TEST_TEMP"):
                tmp = environment["BR_TEST_TEMP"]
                environment.update({"TEMP": tmp, "TMP": tmp, "ADOPTION_TEST_TEMP": tmp, "FROZEN_READER_TEST_TEMP": tmp})
            workers = int((environment.get("BR_RUNTIME_WORKERS") or "1").strip() or "1")
            shard = (environment.get("BR_RUNTIME_SHARD") or "").strip()
            if workers > 1 or shard:
                try:
                    from _run_gate_bundle_parallel import run_b_route_parallel
                except ImportError:
                    from scripts.python._run_gate_bundle_parallel import run_b_route_parallel
                rc, output = run_b_route_parallel(cmd, log_path, environment, workers=workers, shard=shard)
            else:
                rc, output = _run_command(cmd, log_path, environment=environment)
        else:
            rc, output = _run_command(cmd, log_path)
        if output:
            _safe_print(output, end="" if output.endswith("\n") else "\n")
        _safe_print(f"[gate-bundle] END mode={mode} gate={name} rc={rc}")

        if rc != 0:
            failed += 1

        result = {
            "name": name,
            "rc": rc,
            "command": cmd,
            "log": str(log_path).replace("\\", "/"),
        }
        if name == "b_route_runtime_deterministic":
            result["test_selectors"] = list(B_ROUTE_RUNTIME_DETERMINISTIC_TESTS)
            result["execution_scope"] = "offline_synthetic_protocols_only"
        gate_results.append(result)

    exit_code = 0 if (failed == 0 or (mode == "soft" and not strict_soft)) else 1

    summary = {
        "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
        "action": "gate-bundle",
        "run_id": run_id,
        "out_dir": str(out_dir).replace("\\", "/"),
        "mode": mode,
        "strict_soft": strict_soft,
        "total": len(gate_results),
        "failed": failed,
        "skipped": sum(1 for item in gate_results if item.get("skipped")),
        "status": "ok" if exit_code == 0 else "fail",
        "gates": gate_results,
    }

    if mode == "soft":
        failed_gates = [g["name"] for g in gate_results if int(g["rc"]) != 0]
        warning_summary = {
            "failed_gates": failed_gates,
            "failed_count": len(failed_gates),
            "is_warning": len(failed_gates) > 0,
        }
        summary["warning_summary"] = warning_summary
        warning_path = out_dir / "warning-summary.json"
        warning_path.write_text(
            json.dumps(warning_summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if failed_gates:
            print(
                f"GATE_BUNDLE_SOFT_WARNING failed={len(failed_gates)} "
                f"gates={','.join(failed_gates)} out={str(warning_path).replace('\\', '/')}"
            )
            if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
                print(
                    f"::warning title=Soft Gate Failures::"
                    f"{len(failed_gates)} soft gates failed: {', '.join(failed_gates)}"
                )
        else:
            print(
                f"GATE_BUNDLE_SOFT_WARNING failed=0 out={str(warning_path).replace('\\', '/')}"
            )

    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _append_github_step_summary(mode, summary, out_dir)

    print(
        f"GATE_BUNDLE status={summary['status']} mode={mode} "
        f"failed={failed}/{len(gate_results)} out={str((out_dir / 'summary.json')).replace('\\', '/')}"
    )
    return exit_code, summary


def main() -> int:
    _configure_console_streams()
    env_task_links_budget = -1
    try:
        env_task_links_budget = int((os.getenv("TASK_LINKS_MAX_WARNINGS", "") or "-1").strip())
    except ValueError:
        env_task_links_budget = -1

    parser = argparse.ArgumentParser(description="Run grouped hard/soft gates.")
    parser.add_argument(
        "--mode",
        choices=["hard", "soft", "all", "b-route-runtime"],
        default="all",
        help="Bundle mode: hard | soft | all | b-route-runtime (offline controls only)",
    )
    parser.add_argument(
        "--strict-soft",
        action="store_true",
        help="When mode=soft/all, return non-zero if any soft gate fails",
    )
    parser.add_argument(
        "--delivery-profile",
        default=None,
        choices=DELIVERY_PROFILE_CHOICES,
        help="Delivery profile (default: env DELIVERY_PROFILE or fast-ship).",
    )
    parser.add_argument(
        "--task-links-max-warnings",
        type=int,
        default=None,
        help=(
            "Hard fail threshold for check_tasks_all_refs warnings. "
            "-1 disables this budget gate. Default reads TASK_LINKS_MAX_WARNINGS env, then delivery profile."
        ),
    )
    parser.add_argument(
        "--stability-template-hard",
        action="store_true",
        help=(
            "Move acceptance_stability_template from soft gates into hard gates. "
            "Default keeps it in soft gates."
        ),
    )
    parser.add_argument(
        "--task-files",
        nargs="*",
        default=[
            ".taskmaster/tasks/tasks_back.json",
            ".taskmaster/tasks/tasks_gameplay.json",
        ],
        help="Task view files passed to contract-related gates",
    )
    parser.add_argument(
        "--out-dir",
        default="",
        help="Optional output directory root. Default: logs/ci/<YYYY-MM-DD>/gate-bundle/runs/<run-id>",
    )
    parser.add_argument(
        "--run-id",
        default="",
        help="Optional run id. Default auto-derived from CI env vars or local timestamp.",
    )
    parser.add_argument(
        "--retention-days",
        type=int,
        default=14,
        help="Keep gate-bundle runs for at most N days (default: 14).",
    )
    parser.add_argument(
        "--max-runs-per-day",
        type=int,
        default=20,
        help="Keep at most N run directories per day (default: 20).",
    )
    parser.add_argument(
        "--skip-prune-runs",
        action="store_true",
        help="Skip post-run cleanup for gate-bundle/runs retention.",
    )
    args = parser.parse_args()

    task_links_max_warnings = args.task_links_max_warnings
    if task_links_max_warnings is None and env_task_links_budget >= 0:
        task_links_max_warnings = env_task_links_budget
    runtime = resolve_gate_bundle_runtime(
        delivery_profile=args.delivery_profile,
        task_links_max_warnings=task_links_max_warnings,
        stability_template_hard=bool(args.stability_template_hard),
    )
    os.environ["DELIVERY_PROFILE"] = str(runtime["delivery_profile"])

    if args.retention_days < 0:
        print("GATE_BUNDLE status=fail reason=invalid-retention-days")
        return 2
    if args.max_runs_per_day < 1:
        print("GATE_BUNDLE status=fail reason=invalid-max-runs-per-day")
        return 2

    run_id = args.run_id.strip() if isinstance(args.run_id, str) else ""
    if not run_id:
        run_id = _default_run_id()

    if args.out_dir:
        out_root = Path(args.out_dir)
    else:
        out_root = _default_out_root(run_id)

    hard_commands = _hard_gate_commands_with_options(
        args.task_files,
        bool(runtime["stability_template_hard"]),
        int(runtime["task_links_max_warnings"]),
    )
    soft_commands = _soft_gate_commands(args.task_files, bool(runtime["stability_template_hard"]))

    rc: int
    if args.mode == "b-route-runtime":
        rc, _ = _run_group("b-route-runtime", [_b_route_runtime_gate()], args.strict_soft,
                           out_root, run_id, Path.cwd().resolve(), [])
    elif args.mode == "hard":
        rc, _ = _run_group("hard", hard_commands, args.strict_soft, out_root / "hard", run_id, Path.cwd().resolve(), list(args.task_files))
    elif args.mode == "soft":
        rc, _ = _run_group("soft", soft_commands, args.strict_soft, out_root / "soft", run_id, Path.cwd().resolve(), list(args.task_files))
    else:
        hard_rc, hard_summary = _run_group("hard", hard_commands, args.strict_soft, out_root / "hard", run_id, Path.cwd().resolve(), list(args.task_files))
        soft_rc, soft_summary = _run_group("soft", soft_commands, args.strict_soft, out_root / "soft", run_id, Path.cwd().resolve(), list(args.task_files))

        combined = {
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
            "action": "gate-bundle",
            "run_id": run_id,
            "out_dir": str(out_root).replace("\\", "/"),
            "mode": "all",
            "hard": hard_summary,
            "soft": soft_summary,
            "status": "ok" if hard_rc == 0 and soft_rc == 0 else "fail",
        }
        combined_path = out_root / "summary.json"
        combined_path.write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(
            f"GATE_BUNDLE status={combined['status']} mode=all "
            f"hard_failed={hard_summary['failed']} soft_failed={soft_summary['failed']} "
            f"out={str(combined_path).replace('\\', '/')}"
        )
        rc = 0 if combined["status"] == "ok" else 1

    if not args.skip_prune_runs:
        prune = prune_gate_bundle_runs(
            Path("logs") / "ci",
            retention_days=args.retention_days,
            max_runs_per_day=args.max_runs_per_day,
            keep_run_id=run_id,
        )
        prune_path = out_root / "prune-summary.json"
        prune_path.parent.mkdir(parents=True, exist_ok=True)
        prune_path.write_text(json.dumps(prune, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            "GATE_BUNDLE_PRUNE "
            f"deleted={prune['deleted_count']} failed={prune['failed_count']} "
            f"out={str(prune_path).replace('\\', '/')}"
        )

    return rc


if __name__ == "__main__":
    sys.exit(main())
