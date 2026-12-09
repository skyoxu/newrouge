"""Observability constants."""

from __future__ import annotations

import _b_route_codec as codec

SCHEMA_VERSION = "newrouge.b-route-observability.v1"
BASELINE_SCHEMA_VERSIONS: frozenset[str] = frozenset({
    SCHEMA_VERSION,
    "newrouge.b-route-observability-baseline.v1",
})

MAX_LOG_DATES = 60
MAX_BOUNDED_RUNS = 50
MAX_PLANNER_RUN_DIRS = MAX_BOUNDED_RUNS
MAX_OPERATION_DIRS = 200
MAX_FILES_PER_DIR = 500
MAX_JSONL_LINES = 5000

RESERVED_PRODUCER_PREFIXES: tuple[str, ...] = (
    "logs/ci/capability-planning",
    "logs/ci/mvg-planning",
    "logs/ci/capability-recovery",
    "logs/ci/mvg-recovery",
    "logs/ci/mvg-acceptance",
    "logs/ci/b-route-operations",
    "logs/ci/b-route-sources",
    "logs/ci/b-route-source-audit",
    "logs/ci/b-route-planning-input",
    "logs/ci/b-route-task-preview",
    "logs/ci/b-route-task-compilation",
    "logs/ci/b-route-chapter4-binding",
    "logs/ci/b-route-stage5-obligations",
    "logs/ci/b-route-chapter5-readiness",
    "logs/ci/b-route-defect-routing",
    "logs/ci/b-route-chapter7-slice",
    "logs/ci/b-route-reopen",
    "logs/ci/project-health-knowledge",
    "logs/ci/knowledge-planning",
)

_DATED_RESERVED_EXACT: frozenset[str] = frozenset({
    "b-route-sources",
    "b-route-source-audit",
    "b-route-task-compilation",
})
_DATED_RESERVED_PREFIXES: tuple[str, ...] = (
    "sc-review-pipeline-task-",
    "sc-needs-fix-fast-task-",
)

DIAGNOSTIC_CATEGORIES: tuple[str, ...] = (
    "missing_governance",
    "unknown_version",
    "corrupt_reference",
    "drift_or_stale",
    "pending",
    "conflict",
    "budget",
    "execution_fault",
    "semantic",
)

QUALITY_FLOOR_KINDS: tuple[str, ...] = (
    "source_omission",
    "mature_identity_drift",
    "unverified_obligation",
    "failure_reclassification",
    "premature_out_of_scope_implementation",
)

GOVERNANCE_THRESHOLDS: dict[str, bool] = {
    "speedup_gate_enforced": False,
    "cost_reduction_gate_enforced": False,
    "two_hour_wall_clock_gate_enforced": False,
    "fixed_task_count_gate_enforced": False,
    "man_hour_gate_enforced": False,
}

INVARIANTS: dict[str, bool] = {
    "read_only": True,
    "second_state_machine": False,
    "analytics_database_created": False,
    "implicit_global_refresh_performed": False,
    "pointers_advanced": False,
    "original_timestamps_mutated": False,
    "cross_class_proof_allowed": False,
    **GOVERNANCE_THRESHOLDS,
    "process_metrics_can_offset_quality_floor": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}

_REASON_VALUES = frozenset(item.value for item in codec.ReasonCode)
_STAGE_VALUES = frozenset(item.value for item in codec.Stage)
_DIAG_SIX_KEYS = ("reason_code", "stage", "entity_id", "expected", "actual", "resume_ref")

_REASON_TO_CATEGORY: dict[str, str] = {
    codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING.value: "missing_governance",
    codec.ReasonCode.UNPUBLISHED.value: "missing_governance",
    codec.ReasonCode.FILE_NOT_FOUND.value: "missing_governance",
    codec.ReasonCode.MISSING_REQUIRED_FIELD.value: "missing_governance",
    codec.ReasonCode.UNKNOWN_ENTITY.value: "missing_governance",
    codec.ReasonCode.UNKNOWN_SCHEMA.value: "unknown_version",
    codec.ReasonCode.UNKNOWN_CODEC_VERSION.value: "unknown_version",
    codec.ReasonCode.UNKNOWN_VERIFICATION_MODE.value: "unknown_version",
    codec.ReasonCode.SCHEMA_MISMATCH.value: "unknown_version",
    codec.ReasonCode.INVALID_JSON.value: "corrupt_reference",
    codec.ReasonCode.INVALID_UTF8.value: "corrupt_reference",
    codec.ReasonCode.DUPLICATE_KEY.value: "corrupt_reference",
    codec.ReasonCode.NON_FINITE_NUMBER.value: "corrupt_reference",
    codec.ReasonCode.INVALID_TYPE.value: "corrupt_reference",
    codec.ReasonCode.INVALID_REFERENCE.value: "corrupt_reference",
    codec.ReasonCode.INVALID_DIGEST.value: "corrupt_reference",
    codec.ReasonCode.IDENTITY_UNPROVABLE.value: "corrupt_reference",
    codec.ReasonCode.UNSAFE_PATH.value: "corrupt_reference",
    codec.ReasonCode.PATH_UNPROVABLE.value: "corrupt_reference",
    codec.ReasonCode.READ_ERROR.value: "corrupt_reference",
    codec.ReasonCode.SCHEMA_VALIDATION_FAILED.value: "corrupt_reference",
    codec.ReasonCode.SCHEMA_RESOURCE_ERROR.value: "corrupt_reference",
    codec.ReasonCode.UNRESOLVED_REFERENCE.value: "corrupt_reference",
    codec.ReasonCode.UNSUPPORTED_LOCATOR.value: "corrupt_reference",
    codec.ReasonCode.UNKNOWN_FIELD.value: "corrupt_reference",
    codec.ReasonCode.INVALID_ENUM.value: "corrupt_reference",
    codec.ReasonCode.INVALID_ARGUMENT.value: "corrupt_reference",
    codec.ReasonCode.DIGEST_CYCLE.value: "corrupt_reference",
    codec.ReasonCode.DIGEST_MISMATCH.value: "drift_or_stale",
    codec.ReasonCode.INPUT_STALE.value: "drift_or_stale",
    codec.ReasonCode.REVISION_MISMATCH.value: "drift_or_stale",
    codec.ReasonCode.FILE_CHANGED.value: "drift_or_stale",
    codec.ReasonCode.MAPPING_MISMATCH.value: "drift_or_stale",
    codec.ReasonCode.PENDING.value: "pending",
    codec.ReasonCode.CONFLICT.value: "conflict",
    codec.ReasonCode.DUPLICATE_OWNER.value: "conflict",
    codec.ReasonCode.BUDGET_EXHAUSTED.value: "budget",
    codec.ReasonCode.DEPENDENCY_UNAVAILABLE.value: "execution_fault",
    codec.ReasonCode.SEMANTIC_ERROR.value: "semantic",
}
