"""Chapter6 recovery constants."""

from __future__ import annotations

SCHEMA = "newrouge.b-route-chapter6-recovery.v1"
RECOVERY_INPUT_SET_SCHEMA = "newrouge.b-route-chapter6-recovery-input-set.v1"
RECOVERY_INPUT_SET_FILENAME = "recovery-input-set.json"
REOPEN_DIR = "logs/ci/b-route-reopen"

INVARIANT_FLAGS = {
    "runtime_verified": False,
    "default_b_enabled": False,
}

_STOP_LOSS_DIAG_KEYS = (
    "rerun_guard",
    "sc_test_retry_stop_loss",
    "llm_retry_stop_loss",
    "waste_signals",
)

_PRODUCT_ROOT_DIRS = (
    "Game.Core",
    "Game.Core.Tests",
    "Game.Godot",
    "Tests.Godot",
    "Scenes",
    "Scripts",
)

_PRODUCT_FILE_EXTENSIONS = frozenset(
    {
        ".cs",
        ".gd",
        ".tscn",
        ".tres",
        ".res",
        ".json",
        ".cfg",
        ".csproj",
        ".sln",
    }
)

_NON_PRODUCT_PREFIXES = (
    "scripts/python/",
    "scripts/sc/",
    "scripts/ci/",
    "logs/",
    "docs/knowledge/",
    ".taskmaster/",
    "_bmad-output/",
)

_EXCLUDED_DIR_PARTS = frozenset(
    {
        "__pycache__",
        "bin",
        "obj",
        ".godot",
        ".git",
        "node_modules",
    }
)

_READONLY_ROUTE_CONSUMERS = frozenset(
    {
        "resume_task",
        "chapter6_route",
        "inspect_run",
    }
)

_NEEDS_FIX_BLOCKING_STOP_LOSS = frozenset(
    {
        "sc_test_retry_stop_loss",
        "waste_signals",
        "failure_budget_exhausted",
        "repeat_deterministic_failure",
    }
)

_INELIGIBLE_TASK_STATUSES = frozenset(
    {
        "cancelled",
        "canceled",
        "retired",
        "deleted",
    }
)
