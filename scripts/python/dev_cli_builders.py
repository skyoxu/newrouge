#!/usr/bin/env python3
"""Command builders shared by dev_cli entrypoints."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__:
    from . import _dev_cli_builders_quality as _builders_quality, _dev_cli_builders_prototype as _builders_prototype
    from . import _dev_cli_builders_workflow as _builders_workflow, _dev_cli_builders_planning as _builders_planning
    from . import _dev_cli_builders_chapter as _builders_chapter, _dev_cli_builders_verification as _builders_verification
    from . import _dev_cli_builders_inspection as _builders_inspection, _dev_cli_builders_reward as _builders_reward
    from . import _dev_cli_builders_transition as _builders_transition
    from ._plan_mvg_runtime import _LiveModuleProxy
else:
    import _dev_cli_builders_quality as _builders_quality
    import _dev_cli_builders_prototype as _builders_prototype
    import _dev_cli_builders_workflow as _builders_workflow
    import _dev_cli_builders_planning as _builders_planning
    import _dev_cli_builders_chapter as _builders_chapter
    import _dev_cli_builders_verification as _builders_verification
    import _dev_cli_builders_inspection as _builders_inspection
    import _dev_cli_builders_reward as _builders_reward
    import _dev_cli_builders_transition as _builders_transition
    from _plan_mvg_runtime import _LiveModuleProxy


_M = _LiveModuleProxy()
_M.bind(globals())

DEFAULT_GATE_BUNDLE_TASK_FILES = [
    ".taskmaster/tasks/tasks_back.json",
    ".taskmaster/tasks/tasks_gameplay.json",
]


build_gate_bundle_hard_cmd = _builders_quality.build_gate_bundle_hard_cmd
build_legacy_ci_pipeline_cmd = _builders_quality.build_legacy_ci_pipeline_cmd
build_run_dotnet_cmd = _builders_quality.build_run_dotnet_cmd
build_quality_gates_cmd = _builders_quality.build_quality_gates_cmd
build_run_gdunit_hard_cmd = _builders_quality.build_run_gdunit_hard_cmd
build_run_gdunit_full_cmd = _builders_quality.build_run_gdunit_full_cmd
build_preflight_cmd = _builders_quality.build_preflight_cmd
build_smoke_strict_cmd = _builders_quality.build_smoke_strict_cmd
build_run_prototype_tdd_cmd = _builders_prototype.build_run_prototype_tdd_cmd
build_run_prototype_workflow_cmd = _builders_prototype.build_run_prototype_workflow_cmd
build_create_prototype_scene_cmd = _builders_prototype.build_create_prototype_scene_cmd
build_apply_chapter7_status_patch_cmd = _builders_workflow.build_apply_chapter7_status_patch_cmd
build_new_execution_plan_cmd = _builders_workflow.build_new_execution_plan_cmd
build_new_decision_log_cmd = _builders_workflow.build_new_decision_log_cmd
build_resume_task_cmd = _builders_workflow.build_resume_task_cmd
build_inspect_run_cmd = _builders_workflow.build_inspect_run_cmd
build_chapter6_route_cmd = _builders_workflow.build_chapter6_route_cmd
build_run_single_task_chapter6_cmd = _builders_workflow.build_run_single_task_chapter6_cmd
build_run_chapter7_ui_wiring_cmd = _builders_workflow.build_run_chapter7_ui_wiring_cmd
build_run_chapter7_backlog_gap_cmd = _builders_workflow.build_run_chapter7_backlog_gap_cmd
build_detect_project_stage_cmd = _builders_workflow.build_detect_project_stage_cmd
build_doctor_project_cmd = _builders_workflow.build_doctor_project_cmd
build_check_directory_boundaries_cmd = _builders_workflow.build_check_directory_boundaries_cmd
build_project_health_scan_cmd = _builders_workflow.build_project_health_scan_cmd
build_serve_project_health_cmd = _builders_workflow.build_serve_project_health_cmd


def enforce_paid_api_opt_in(backend: str | None, *, allow_paid_api: bool = False, repo_root: str | Path = ".") -> None:
    return _builders_planning.enforce_paid_api_opt_in(_M, backend, allow_paid_api=allow_paid_api, repo_root=repo_root)


def _resolve_cli_plane_b_runner(raw_runner: str | None, repo_root: str | Path) -> str:
    return _builders_planning._resolve_cli_plane_b_runner(_M, raw_runner, repo_root)


_validate_max_workers_argument = _builders_planning._validate_max_workers_argument


def build_plan_capabilities_cmd(args) -> list[str]:
    return _builders_planning.build_plan_capabilities_cmd(_M, args)


_planning_stage_arguments = _builders_planning._planning_stage_arguments


def _runtime_arguments(args, cmd):
    return _builders_planning._runtime_arguments(_M, args, cmd)


def build_plan_mvg_cmd(args) -> list[str]:
    return _builders_planning.build_plan_mvg_cmd(_M, args)


def build_b_route_task_preview_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_task_preview_cmd(_M, args)


def build_b_route_task_compile_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_task_compile_cmd(_M, args)


def build_b_route_task_origin_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_task_origin_cmd(_M, args)


def build_b_route_chapter4_binding_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_chapter4_binding_cmd(_M, args)


def build_b_route_input_set_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_input_set_cmd(_M, args)


def build_b_route_stage5_obligations_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_stage5_obligations_cmd(_M, args)


def build_b_route_chapter5_readiness_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_chapter5_readiness_cmd(_M, args)


def build_b_route_chapter6_gate_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_chapter6_gate_cmd(_M, args)


def build_b_route_defect_routing_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_defect_routing_cmd(_M, args)


def build_b_route_chapter7_slice_cmd(args) -> list[str]:
    return _builders_chapter.build_b_route_chapter7_slice_cmd(_M, args)


def build_b_route_entrypoint_parity_cmd(args) -> list[str]:
    return _builders_verification.build_b_route_entrypoint_parity_cmd(_M, args)


IMPACT_CLOSURE_FORBIDDEN_FLAGS = ("write", "apply", "commit", "mutate_tasks", "publish", "set_status", "retire")


def build_b_route_impact_closure_cmd(args) -> list[str]:
    return _builders_verification.build_b_route_impact_closure_cmd(_M, args)


VERIFICATION_SCOPE_FORBIDDEN_FLAGS = ("write", "apply", "commit", "mutate_tasks", "publish", "set_status", "retire",
                                      "mark_done", "claim_passed")


def build_b_route_verification_scope_cmd(args) -> list[str]:
    return _builders_verification.build_b_route_verification_scope_cmd(_M, args)


def build_run_mvg_acceptance_cmd(args) -> list[str]:
    return _builders_verification.build_run_mvg_acceptance_cmd(_M, args)


COMPLETION_VERDICT_FORBIDDEN_FLAGS = (
    "write",
    "apply",
    "commit",
    "mutate_tasks",
    "publish",
    "set_status",
    "retire",
    "mark_done",
    "claim_passed",
)


def build_b_route_completion_verdict_cmd(args) -> list[str]:
    return _builders_verification.build_b_route_completion_verdict_cmd(_M, args)


KNOWLEDGE_PROJECTION_FORBIDDEN_FLAGS = (
    "write",
    "apply",
    "commit",
    "publish",
    "mutate_tasks",
    "set_status",
)
KNOWLEDGE_PROJECTION_MODES = ("workspace_preview", "attempt", "stable", "stabilized", "main")


def build_b_route_knowledge_projection_cmd(args) -> list[str]:
    return _builders_inspection.build_b_route_knowledge_projection_cmd(_M, args)


PLANNING_PAGE_ACTIONS = ("inspect", "3a_sources", "3b_capability", "3b_mvg", "3b_adoption",
                         "3c_task_preview", "3c_task_compile", "chapter6")
PLANNING_PAGE_FORBIDDEN_FLAGS = ("allow_unready", "allow_unready_draft", "draft", "skip_gate", "reset_budget",
                                 "switch_task_origin", "delete_b_origin")
PLANNING_PAGE_OPTIONAL = (
    "invocation_mode", "request_json", "stage", "scope_id", "plan_id", "flow_id", "capability_id", "task_id",
    "run_id", "operation_id", "attempt_id", "audit_ref", "manifest", "source_set", "prepared", "candidate",
    "accounted", "request_ref", "planning_contract", "prepared_ref", "planning_profile", "runner", "sub_action",
    "recovery_target", "protection_ref", "change_intents", "expected_model", "completed_extraction_ref",
    "request_budget", "active_budget_seconds", "timeout_seconds", "citation_guidance", "report", "events_log",
)


def build_b_route_planning_page_cmd(args) -> list[str]:
    return _builders_inspection.build_b_route_planning_page_cmd(_M, args)


OBSERVABILITY_FORBIDDEN_FLAGS = (
    "apply", "write", "commit", "publish", "mutate_tasks", "set_status", "refresh_knowledge",
)


def build_b_route_observability_cmd(args) -> list[str]:
    return _builders_inspection.build_b_route_observability_cmd(_M, args)


CONSUMER_ALIGNMENT_FORBIDDEN_FLAGS = (
    "apply", "switch_default_b", "retire_a", "write_tasks", "publish",
    "refresh_knowledge", "write", "commit", "mutate_tasks", "set_status",
)


def build_b_route_consumer_alignment_cmd(args) -> list[str]:
    return _builders_inspection.build_b_route_consumer_alignment_cmd(_M, args)


E2E_MATRIX_FORBIDDEN_FLAGS = (
    "apply", "switch_default_b", "retire_a", "write_tasks", "publish",
    "refresh_knowledge", "write", "commit", "mutate_tasks", "set_status",
)


def build_b_route_e2e_matrix_cmd(args) -> list[str]:
    return _builders_inspection.build_b_route_e2e_matrix_cmd(_M, args)


REWARD_SCOPE_FORBIDDEN_FLAGS = (
    "apply", "switch_default_b", "retire_a", "write_tasks", "publish",
    "refresh_knowledge", "write", "commit", "mutate_tasks", "set_status",
    "create_tasks", "create_readiness",
)


def build_b_route_reward_scope_cmd(args) -> list[str]:
    return _builders_reward.build_b_route_reward_scope_cmd(_M, args)


REWARD_ADOPTION_VERIFY_FORBIDDEN_FLAGS = (
    "apply", "switch_default_b", "retire_a", "write_tasks", "publish",
    "refresh_knowledge", "write", "commit", "mutate_tasks", "set_status",
    "create_tasks", "create_readiness", "draft", "allow_unready",
)


def build_b_route_reward_adoption_verify_cmd(args) -> list[str]:
    return _builders_reward.build_b_route_reward_adoption_verify_cmd(_M, args)


REWARD_BINDING_VERIFY_FORBIDDEN_FLAGS = (
    "apply", "switch_default_b", "retire_a", "write_tasks", "publish",
    "refresh_knowledge", "write", "commit", "mutate_tasks", "set_status",
    "create_tasks", "create_readiness", "draft", "allow_unready",
)


def build_b_route_reward_binding_verify_cmd(args) -> list[str]:
    return _builders_reward.build_b_route_reward_binding_verify_cmd(_M, args)


REWARD_CORE_VERIFY_FORBIDDEN_FLAGS = (
    "apply", "switch_default_b", "retire_a", "write_tasks", "publish",
    "refresh_knowledge", "write", "commit", "mutate_tasks", "set_status",
    "create_tasks", "create_readiness", "draft", "allow_unready",
)


def build_b_route_reward_core_verify_cmd(args) -> list[str]:
    return _builders_reward.build_b_route_reward_core_verify_cmd(_M, args)


REWARD_ADAPTER_VERIFY_FORBIDDEN_FLAGS = REWARD_CORE_VERIFY_FORBIDDEN_FLAGS


def build_b_route_reward_adapter_verify_cmd(args) -> list[str]:
    return _builders_reward.build_b_route_reward_adapter_verify_cmd(_M, args)


REWARD_CONTINUE_VERIFY_FORBIDDEN_FLAGS = REWARD_CORE_VERIFY_FORBIDDEN_FLAGS


def build_b_route_reward_continue_verify_cmd(args) -> list[str]:
    return _builders_reward.build_b_route_reward_continue_verify_cmd(_M, args)


REWARD_DUAL_PATH_VERIFY_FORBIDDEN_FLAGS = (
    *REWARD_CORE_VERIFY_FORBIDDEN_FLAGS,
    "enable_b",
    "switch_default",
    "skip_contract_probes",
)


def build_verify_b_route_reward_dual_path_evidence_cmd(args) -> list[str]:
    return _builders_transition.build_verify_b_route_reward_dual_path_evidence_cmd(_M, args)


build_b_route_reward_dual_path_verify_cmd = build_verify_b_route_reward_dual_path_evidence_cmd


DEFAULT_SWITCH_VERIFY_FORBIDDEN_FLAGS = (
    *REWARD_DUAL_PATH_VERIFY_FORBIDDEN_FLAGS,
    "apply",
    "write",
    "commit",
    "publish",
    "mutate_tasks",
    "retire_a",
    "write_tasks",
    "refresh_knowledge",
    "set_status",
    "create_tasks",
    "create_readiness",
    "draft",
    "allow_unready",
)


def build_verify_b_route_default_switch_cmd(args) -> list[str]:
    return _builders_transition.build_verify_b_route_default_switch_cmd(_M, args)


build_b_route_default_switch_verify_cmd = build_verify_b_route_default_switch_cmd


def build_b_route_default_switch_cmd(args) -> list[str]:
    return _builders_transition.build_b_route_default_switch_cmd(_M, args)


A_EXIT_GATE_FORBIDDEN_FLAGS: tuple[str, ...] = (
    "apply",
    "revoke",
    "retire_a",
    "delete_code",
    "write",
    "commit",
    "publish",
    "mutate_tasks",
    "write_tasks",
    "set_status",
    "force",
    "use_cached_allow",
    "draft",
    "allow_unready",
    "refresh_knowledge",
    "create_tasks",
    "create_readiness",
)


def build_b_route_a_exit_gate_cmd(args) -> list[str]:
    return _builders_transition.build_b_route_a_exit_gate_cmd(_M, args)


A_REVOCATION_FORBIDDEN_FLAGS: tuple[str, ...] = (
    "force",
    "use_cached_allow",
    "bypass_59_gate",
    "delete_code",
    "delete_source",
    "mutate_tasks",
    "write_tasks",
    "set_status",
    "draft",
    "allow_unready",
    "refresh_knowledge",
    "mark_done",
    "create_tasks",
    "create_readiness",
)


def build_b_route_a_revocation_cmd(args) -> list[str]:
    return _builders_transition.build_b_route_a_revocation_cmd(_M, args)


MIGRATION_CLOSEOUT_FORBIDDEN_FLAGS: tuple[str, ...] = (
    "apply",
    "rollback_live",
    "force_epic_done",
    "retire_a",
    "write",
    "commit",
    "publish",
    "mutate_tasks",
    "create_tasks",
    "create_readiness",
    "draft",
    "allow_unready",
    "force",
)


def build_b_route_migration_closeout_cmd(args) -> list[str]:
    return _builders_transition.build_b_route_migration_closeout_cmd(_M, args)
