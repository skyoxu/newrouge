"""Build ordered hard-gate commands and their configured checks."""

from __future__ import annotations

from typing import Any


_OBLIGATION_UNIT_TESTS = (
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
    "scripts.sc.tests.test_unit_evidence_consumers",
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
)


def _source_documents(m, task_files):
    return [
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
    ]


def _contract_guards(m):
    return [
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
    ]


def _test_conventions(m):
    return [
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
    ]


def _task_obligations(m, task_files):
    return [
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
                *_OBLIGATION_UNIT_TESTS,
                "-v",
            ],
        },
    ]


def _topology_checks(m):
    return [
        {
            "name": "semantic_topology_validate",
            "cmd": ["py", "-3", "scripts/python/validate_semantic_topology.py"],
        },
        {
            "name": "semantic_topology_worktree_validate",
            "cmd": ["py", "-3", "scripts/python/validate_semantic_topology.py", "--worktree"],
        },
    ]


def _workflow_checks(m):
    return [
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


def _hard_gate_commands(m, task_files: list[str], task_links_max_warnings: int) -> list[dict[str, Any]]:
    commands = [
        *_source_documents(m, task_files),
        *_contract_guards(m),
        *_test_conventions(m),
        *_task_obligations(m, task_files),
        *_topology_checks(m),
        *_workflow_checks(m),
    ]
    commands.append(m._b_route_runtime_gate())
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


def _acceptance_stability_gate(m, task_files: list[str]) -> dict[str, Any]:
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
    m,
    task_files: list[str],
    stability_template_hard: bool,
    task_links_max_warnings: int,
) -> list[dict[str, Any]]:
    commands = m._hard_gate_commands(task_files, task_links_max_warnings)
    if stability_template_hard:
        commands.append(m._acceptance_stability_gate(task_files))
    return commands
