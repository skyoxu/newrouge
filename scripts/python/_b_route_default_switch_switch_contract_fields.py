"""Switch contract fields."""

import _planning_apply_journal as journal
import _b_route_reward_dual_path_evidence as dual_path
import _b_route_task_resolver as task_resolver


PRODUCER = "policy_switch"
OPERATION_SCHEMA = journal.POLICY_SWITCH_SCHEMA
REQUEST_SCHEMA = journal.POLICY_SWITCH_REQUEST
REHEARSAL_RECEIPT_SCHEMA = "newrouge.b-route-default-switch-rehearsal.v1"
SWITCH_RECORD_SCHEMA = "newrouge.b-route-default-switch-record.v1"
VERIFY_REPORT_SCHEMA = "newrouge.b-route-default-switch-verify.v1"

DEFAULT_OPERATION_ID = "OP-b-route-default-switch-58"
TARGET_SCOPE = "policy:default"
CONTRACT_VERSION = "newrouge.b-route-policy.v1"

POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
SWITCH_COMMIT_PATH = "docs/planning/b-route/commits/OP-b-route-default-switch-58.json"
SWITCH_RECORD_PATH = "docs/planning/b-route/default-switch-record.v1.json"
REWARD_DUAL_PATH_EVIDENCE_PATH = dual_path.EXPECTED_EVIDENCE_PATH
ADR_0040_PATH = task_resolver.ADR_0040
CHAPTER3_TASK_SCOPE_PATH = task_resolver.CHAPTER3_TASK_SCOPE
DEFAULT_REHEARSAL_LOG_PATH = "logs/ci/2026-12-01/story-5-8/rehearsal-receipt.json"
OWNING_DOC_PATH = "docs/workflows/b-route-default-switch.md"

EXPECTED_B_TASK_IDS: tuple[int, ...] = (134, 135)
PRESERVED_LEGACY_REF_TASK_IDS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
EXPECTED_PLAN_ID = dual_path.DEFAULT_PLAN_ID

PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = (
    "knowledge/indexes/current.json",
    "knowledge/indexes/last-known-good.json",
)

E2E_PREREQ_FILES: tuple[str, ...] = (
    "scripts/python/_b_route_e2e_fault_matrix.py",
    "scripts/python/verify_b_route_e2e_fault_matrix.py",
    "scripts/python/tests/test_b_route_e2e_fault_matrix.py",
    "docs/workflows/b-route-e2e-fault-matrix.md",
)

STATIC_INVARIANTS: dict[str, bool] = {
    "a_write_compatibility_retired": False,
    "runtime_verified": False,
    "whole_game_accepted": False,
    "publish_pointer_mutated": False,
    "second_state_machine_created": False,
    "workflow_md_mutated": False,
    "formal_schemas_untouched": True,
}

FLAGS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}
