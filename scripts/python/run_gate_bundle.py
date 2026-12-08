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

from functools import partial as _bind_gate
try:
    import _run_gate_bundle_runner as _gate_runner
    import _run_gate_bundle_hard_commands as _gate_hard_commands
    import _run_gate_bundle_run_group as _gate_run_group
    import _run_gate_bundle_cli as _gate_cli
    from _plan_mvg_runtime import _LiveModuleProxy
except ImportError:
    from scripts.python import _run_gate_bundle_runner as _gate_runner
    from scripts.python import _run_gate_bundle_hard_commands as _gate_hard_commands
    from scripts.python import _run_gate_bundle_run_group as _gate_run_group
    from scripts.python import _run_gate_bundle_cli as _gate_cli
    from scripts.python._plan_mvg_runtime import _LiveModuleProxy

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


_M = _LiveModuleProxy()
_M.bind(globals())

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
_b_route_runtime_gate = _bind_gate(_gate_runner._b_route_runtime_gate, _M)
_configure_console_streams = _bind_gate(_gate_runner._configure_console_streams, _M)


def _safe_print(text: str, *, end: str = "\n") -> None:
    return _gate_runner._safe_print(_M, text, end=end)
_existing_task_files = _bind_gate(_gate_runner._existing_task_files, _M)


def _skip_reason_for_gate(name: str, *, repo_root: Path, task_files: list[str], mode: str = "") -> str | None:
    return _gate_runner._skip_reason_for_gate(_M, name, repo_root=repo_root, task_files=task_files, mode=mode)
_today = _bind_gate(_gate_runner._today, _M)
_default_run_id = _bind_gate(_gate_runner._default_run_id, _M)
_default_out_root = _bind_gate(_gate_runner._default_out_root, _M)


def resolve_gate_bundle_runtime(*, delivery_profile: str | None, task_links_max_warnings: int | None = None, stability_template_hard: bool = False) -> dict[str, Any]:
    return _gate_runner.resolve_gate_bundle_runtime(
        _M, delivery_profile=delivery_profile, task_links_max_warnings=task_links_max_warnings, stability_template_hard=stability_template_hard,
    )
_resolve_gate_command = _bind_gate(_gate_runner._resolve_gate_command, _M)


def _run_command(cmd: list[str], log_path: Path, *, environment: dict[str, str] | None = None) -> tuple[int, str]:
    return _gate_runner._run_command(_M, cmd, log_path, environment=environment)


def _hard_gate_commands(task_files: list[str], task_links_max_warnings: int = -1) -> list[dict[str, Any]]:
    return _gate_hard_commands._hard_gate_commands(_M, task_files, task_links_max_warnings)
_acceptance_stability_gate = _bind_gate(_gate_hard_commands._acceptance_stability_gate, _M)


def _hard_gate_commands_with_options(
    task_files: list[str],
    stability_template_hard: bool,
    task_links_max_warnings: int = -1,
) -> list[dict[str, Any]]:
    return _gate_hard_commands._hard_gate_commands_with_options(
        _M, task_files, stability_template_hard, task_links_max_warnings,
    )
_soft_gate_commands = _bind_gate(_gate_run_group._soft_gate_commands, _M)
_append_github_step_summary = _bind_gate(_gate_run_group._append_github_step_summary, _M)
_run_group = _bind_gate(_gate_run_group._run_group, _M)


def main() -> int:
    return _gate_cli.main(_M)


if __name__ == "__main__":
    sys.exit(main())
