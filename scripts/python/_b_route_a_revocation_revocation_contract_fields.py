"""Revocation contract fields."""

import _planning_apply_journal as journal
import _b_route_a_exit_gate as a_exit_gate


PRODUCER = "a_revocation"
OPERATION_SCHEMA = journal.A_REVOCATION_SCHEMA
REQUEST_SCHEMA = journal.A_REVOCATION_REQUEST
REPORT_SCHEMA = "newrouge.b-route-a-revocation.v1"
COMPLETION_SCHEMA = "newrouge.b-route-story-5-10-completion.v1"

DEFAULT_OPERATION_ID = "OP-b-route-a-revocation-510"
TARGET_SCOPE = "policy:default"
CONTRACT_VERSION = "newrouge.b-route-policy.v1"

POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
ADR_0040_PATH = a_exit_gate.ADR_0040_PATH
REWARD_DUAL_PATH_EVIDENCE_PATH = a_exit_gate.REWARD_DUAL_PATH_EVIDENCE_PATH
SPRINT_STATUS_PATH = "_bmad-output/implementation-artifacts/b-route/sprint-status.yaml"
OWNING_DOC_PATH = "docs/workflows/b-route-a-revocation.md"

REVOKED_ALLOWED_A_OPERATIONS: tuple[str, ...] = (
    "resume-task",
    "chapter6-route",
)
ACTIVE_A_OPERATIONS: tuple[str, ...] = (
    "resume-task",
    "chapter6-route",
    "run-single-task-chapter6",
)
EXPECTED_B_TASK_IDS: tuple[int, ...] = (134, 135)

PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = a_exit_gate.PROTECTED_KNOWLEDGE_POINTERS

SOURCE_CODE_SUFFIXES: tuple[str, ...] = (
    ".py",
    ".cs",
    ".gd",
    ".tscn",
    ".tres",
    ".csproj",
    ".sln",
    ".ps1",
    ".sh",
    ".yml",
    ".yaml",
    ".md",
)

# Live legacy-A write compatibility locations audited read-only by the 3-requirement
# Story 5.10 completion truth gate (never auto-deleted by journal).
LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS: tuple[dict[str, str], ...] = (
    {
        "id": "default_switch_active_a_write_op",
        "path": "scripts/python/_b_route_default_switch.py",
        "token": '"run-single-task-chapter6"',
        "description": "Legacy A write operation allowlist in _b_route_default_switch.py",
    },
    {
        "id": "chapter6_gate_frozen_a_ready_path",
        "path": "scripts/python/_b_route_chapter6_gate.py",
        "token": '"frozen_a_ready"',
        "description": "Legacy frozen-A execution authorization branch in _b_route_chapter6_gate.py",
    },
    {
        "id": "task_resolver_frozen_a_candidate_path",
        "path": "scripts/python/_b_route_task_resolver.py",
        "token": "def _resolve_frozen_a_candidate",
        "description": "Frozen-A candidate write resolution branch in _b_route_task_resolver.py",
    },
)

FLAGS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}

STATIC_SAFETY_INVARIANTS: dict[str, bool] = {
    "journal_deletes_source_code": False,
    "automatic_source_code_restoration": False,
    "gate_5_9_pass_substitutes_for_5_10": False,
    "publish_pointer_mutated": False,
    "workflow_md_mutated": False,
    "formal_schemas_untouched": True,
    "runtime_verified": False,
    "whole_game_accepted": False,
}
