"""Entrypoint parity constants."""

from __future__ import annotations


SCHEMA = "newrouge.b-route-entrypoint-parity.v1"
PAGE_TRIGGER_SCHEMA = "newrouge.b-route-page-trigger.v1"
EPIC3_HANDOFF_SCHEMA = "newrouge.b-route-epic3-handoff.v1"
RUNTIME_GATE_SCHEMA = "newrouge.b-route-runtime-gate.v1"
WIN_CONCURRENCY_SCHEMA = "newrouge.b-route-win-concurrency.v1"

INVARIANT_FLAGS = {
    "runtime_verified": False,
    "default_b_enabled": False,
}

VALID_PAGE_ACTIONS = frozenset({"gate", "execute", "resume", "route"})
VALID_PAGE_MODES = frozenset({"main", "workspace"})

_PAGE_ACTION_TO_OPERATION = {
    "gate": "implement",
    "execute": "implement",
    "resume": "resume",
    "route": "route",
}

PUBLICATION_POINTER_PATHS = (
    "docs/knowledge/published/current.json",
    "docs/knowledge/published/last-known-good.json",
    "logs/ci/project-health-knowledge/latest.json",
    "logs/ci/project-health-knowledge/runtime/latest.json",
)

SPOOFED_CLIENT_CACHE_KEYS = (
    "cached_readiness",
    "cached_input_set_digest",
    "cached_status",
    "cached_gate",
    "cached_route",
    "precomputed_ready",
)

FORBIDDEN_BYPASS_KEYS = (
    "skip_live_gate",
    "trust_latest_json",
    "trust_scan_snapshot",
    "summary_authorization",
)

_INELIGIBLE_TASK_STATUSES = frozenset({"cancelled", "canceled", "retired", "deleted"})

EPIC3_CONSUMERS = (
    "scripts/python/_b_route_task_preview.py",
    "scripts/python/compile_b_route_tasks.py",
    "scripts/python/_b_route_task_resolver.py",
    "scripts/python/_b_route_chapter4_binding.py",
    "scripts/python/_b_route_input_set.py",
    "scripts/python/_b_route_stage5_obligations.py",
    "scripts/python/_b_route_chapter5_readiness.py",
    "scripts/python/_b_route_chapter6_gate.py",
    "scripts/python/_b_route_chapter6_recovery.py",
    "scripts/python/_b_route_defect_routing.py",
    "scripts/python/_b_route_chapter7_slice.py",
    "scripts/python/_b_route_entrypoint_parity.py",
    "scripts/python/check_b_route_entrypoint_parity.py",
    "scripts/python/_project_health_http.py",
    "scripts/python/project_health_runtime.py",
    "scripts/python/run_single_task_chapter6_lane.py",
    "scripts/sc/run_review_pipeline.py",
    "scripts/sc/llm_review_needs_fix_fast.py",
    "scripts/python/resume_task.py",
    "scripts/python/chapter6_route.py",
    "scripts/python/_mvg_obligations.py",
)

_CONSUMER_REQUIRED_SYMBOLS: dict[str, tuple[str, ...]] = {
    "scripts/python/_project_health_http.py": (
        "handle_page_b_route_trigger",
        "enforce_mvg_manifest_gate",
        "acquire_runtime_scope_leases",
    ),
    "scripts/python/project_health_runtime.py": (
        "enforce_runtime_task_gate",
        "acquire_runtime_scope_leases",
    ),
    "scripts/python/run_single_task_chapter6_lane.py": (
        "guarded_chapter6_execution",
    ),
    "scripts/sc/run_review_pipeline.py": (
        "enforce_internal_script_gate",
    ),
    "scripts/sc/llm_review_needs_fix_fast.py": (
        "enforce_internal_script_gate",
    ),
    "scripts/python/resume_task.py": (
        "evaluate_chapter6_recovery",
        "build_chapter6_handoff_summary",
    ),
    "scripts/python/chapter6_route.py": (
        "evaluate_chapter6_recovery",
        "build_chapter6_handoff_summary",
    ),
    "scripts/python/_mvg_obligations.py": (
        "enforce_internal_script_gate",
    ),
}

EPIC3_CLI_COMMANDS = (
    "b-route-task-preview",
    "b-route-task-compile",
    "b-route-task-origin",
    "b-route-chapter4-binding",
    "b-route-input-set",
    "b-route-stage5-obligations",
    "b-route-chapter5-readiness",
    "b-route-chapter6-gate",
    "b-route-defect-routing",
    "b-route-chapter7-slice",
    "b-route-entrypoint-parity",
)

EPIC3_OWNING_DOCS = (
    "docs/workflows/b-route-task-preview.md",
    "docs/workflows/b-route-task-compilation.md",
    "docs/workflows/b-route-task-origin-resolution.md",
    "docs/workflows/b-route-chapter4-binding.md",
    "docs/workflows/b-route-input-set-resolution.md",
    "docs/workflows/b-route-stage5-obligations.md",
    "docs/workflows/b-route-chapter5-readiness.md",
    "docs/workflows/b-route-chapter6-gate.md",
    "docs/workflows/b-route-chapter6-recovery.md",
    "docs/workflows/b-route-defect-routing.md",
    "docs/workflows/b-route-chapter7-slice.md",
    "docs/workflows/b-route-entrypoint-parity.md",
    "docs/workflows/project-health-knowledge.md",
    "docs/workflows/stable-public-entrypoints.md",
    "docs/workflows/script-entrypoints-index.md",
    "AGENTS.md",
    ".agents/skills/workflow-chapter6-single-task-daily-loop/SKILL.md",
)

_DOC_REQUIRED_ANCHORS: dict[str, tuple[str, ...]] = {
    "docs/workflows/b-route-entrypoint-parity.md": (
        "b-route-entrypoint-parity",
        "/api/knowledge/b-route",
        "--epic3-handoff",
        "--handoff-report",
    ),
    "docs/workflows/project-health-knowledge.md": (
        "/api/knowledge/b-route",
    ),
    "docs/workflows/stable-public-entrypoints.md": (
        "b-route-entrypoint-parity",
    ),
    "docs/workflows/script-entrypoints-index.md": (
        "check_b_route_entrypoint_parity.py",
    ),
    "AGENTS.md": (
        "b-route-entrypoint-parity",
        "/api/knowledge/b-route",
    ),
}

UNIMPLEMENTED_EPIC4_EPIC5_CAPABILITIES = {
    "selective_verification_scope_runner": False,
    "complete_b_route_knowledge_progress_display": False,
    "reward_slice_end_to_end_pilot_executed": False,
    "full_repository_b_migration_completed": False,
    "cumulative_full_mvg_runtime_verified": False,
}

_COMPLETED_JOURNAL_STATES = frozenset({"completed", "complete", "published", "committed", "done", "cleaned"})
_INCOMPLETE_JOURNAL_STATES = frozenset(
    {
        "pending",
        "in_progress",
        "in-progress",
        "prepared",
        "reserved",
        "applying",
        "applied",
        "verifying",
        "verified",
        "publishing",
        "interrupted",
        "partial",
    }
)
