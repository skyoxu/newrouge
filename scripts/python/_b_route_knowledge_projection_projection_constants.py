"""Knowledge projection constants."""

from __future__ import annotations

import re
import _b_route_codec as codec

SCHEMA_VERSION = "newrouge.b-route-knowledge-projection.v1"
VALID_MODES = ("workspace_preview", "attempt", "stable", "stabilized", "main")
WORKSPACE_TOPOLOGY_VIEWS = ("attempt", "stable", "stabilized")

EVIDENCE_LEVELS = (
    "real_engine_input",
    "scene_method",
    "static_tscn_wiring",
    "unit_deterministic",
    "other_verification",
    "manual_independent",
    "unverified",
)
PLANNING_STATES = (
    "legacy_unmapped",
    "3b_adopted_awaiting_3c",
    "partial_planning",
    "3c_compiled",
    "stage4_bound",
    "stage5_bound",
    "non_flow_governed",
    "planned_future",
    "stale",
    "blocked",
    "revoked",
)
IMPLEMENTATION_STATES = (
    "no_task_yet",
    "pending",
    "in_progress",
    "done_in_taskmaster",
    "planned_unimplemented",
    "not_applicable_non_flow",
)
RUNTIME_STATES = (
    "unverified",
    "passed_local_task",
    "passed_flow_scope",
    "passed_cumulative_mvg",
    "passed_other_verification",
    "failed",
    "stale_revision",
    "workspace_only",
)
OBLIGATION_CLASSES = ("existing_required", "current_new", "out_of_scope_future", "other_verification", "manual_checks")

B_ROUTE_BASE = "docs/planning/b-route/"
CATALOG_PATH = B_ROUTE_BASE + "catalog.v1.json"
ORIGINS_PATH = B_ROUTE_BASE + "task-origins.v1.json"
DEFAULT_ORIGINS_PATH = ORIGINS_PATH
RECORD_SCHEMAS = {
    "catalog": "newrouge.b-route-catalog.v1",
    "plan": codec.PLAN_SCHEMA,
    "binding": "newrouge.b-route-binding.v1",
    "commit": "newrouge.b-route-commit.v1",
    "policy": "newrouge.b-route-policy.v1",
    "origins": "newrouge.b-route-origins.v1",
}
MVG_SCHEMA = "newrouge.mvg-integration.v1"
RECEIPT_SCHEMA = "newrouge.b-route-execution-receipt.v1"
RECOVERY_SCHEMA = "newrouge.mvg-completed-registry.v1"
SOURCE_SET_PATH = "docs/workflows/chapter3-source-set.json"
TOPOLOGY_BASE = "docs/planning/semantic-topology/"
SOURCE_BLOCKS_PATH = TOPOLOGY_BASE + "source-blocks.v1.json"
REQUIREMENT_PATHS = (TOPOLOGY_BASE + "requirements.v1.json", TOPOLOGY_BASE + "semantic-requirements.v1.json")
CAPABILITIES_PATH = TOPOLOGY_BASE + "capabilities.v1.json"
TOPOLOGY_EDGES_PATH = TOPOLOGY_BASE + "topology-edges.v1.json"
TASK_FILES = (
    ".taskmaster/tasks/tasks.json",
    ".taskmaster/tasks/tasks_back.json",
    ".taskmaster/tasks/tasks_gameplay.json",
)
MVG_MANIFEST_DIR = "docs/testing/mvg"
SOURCE_EXCLUSIONS_PATH = "knowledge/policies/source-exclusions.v1.json"

PROTECTED_POINTERS = (
    "knowledge/indexes/current.json",
    "knowledge/indexes/last-known-good.json",
    "logs/ci/project-health-knowledge/latest.json",
    "logs/ci/project-health-knowledge/runtime/latest.json",
)
PROTECTED_TREES = ("docs/planning/b-route/", ".taskmaster/tasks/")

OPERATIONS_STORE = "logs/ci/b-route-operations"
PENDING_MARKERS = ("docs/planning/b-route/capability-apply.pending.json",
                   "docs/planning/semantic-topology/capability-apply.pending.json")
LEGACY_PLANNING_DIRS = ("logs/ci/mvg-planning", "logs/ci/capability-planning")
BOUNDED_JOURNAL_DIRS = ("logs/ci/b-route-chapter4-binding", "logs/ci/b-route-stage5-obligations")
REOPEN_ROOT = "logs/ci/b-route-reopen"
MVG_ACCEPTANCE_DIR = "logs/ci/mvg-acceptance"
RUNTIME_DIR = "logs/ci/project-health-knowledge/runtime"
KNOWLEDGE_PLANNING_DIR = "logs/ci/knowledge-planning"
MVG_PLANNING_DIR = "logs/ci/mvg-planning"
RECOVERY_DIR = "logs/ci/mvg-recovery"
RESERVED_REPORT_PREFIXES = (
    "logs/ci/mvg-recovery", "logs/ci/project-health-knowledge", "logs/ci/b-route-operations",
    "logs/ci/b-route-reopen", "logs/ci/mvg-acceptance", "logs/ci/mvg-planning", "logs/ci/capability-planning",
    "logs/ci/knowledge-planning", "logs/ci/b-route-chapter4-binding", "logs/ci/b-route-stage5-obligations",
)

MAX_SCAN_FILES = 500
MAX_RUNTIME_RUNS = 200
MAX_IMPACT_ROOTS = 200
MAX_MATERIALIZED_FILES = 6000
TERMINAL_JOURNAL_STATES = frozenset({
    "completed", "complete", "committed", "published", "succeeded", "success", "done", "resolved",
    "compensated", "aborted", "rolled_back", "superseded", "closed", "aborted_resolved",
})
PARTIAL_JOB_STATUSES = frozenset({"queued", "running", "paused", "failed", "partial", "recoverable", "cancelled", "canceled"})
NON_FLOW_DISPOSITIONS = frozenset({
    "non_flow", "other_verification", "deferred", "global_constraint", "quality_gate", "adr",
})
UNRESOLVED_DISPOSITIONS = frozenset({"source_gap", "unresolved"})
NON_FLOW_SINKS = frozenset({"deferred", "global_constraint", "quality_gate", "adr"})
LOGICAL_FOUR_PART = ("state_change", "action_or_handoff", "user_visible_feedback", "verification_entry")
CUMULATIVE_SCOPES = frozenset({"full", "cumulative", "full_mvg", "full-mvg"})
SCOPED_SCOPES = frozenset({"scoped", "partial", "critical", "flow", "selective"})
MATERIALIZE_PREFIXES = (
    "docs/planning/", ".taskmaster/tasks/", "docs/testing/mvg/", "Game.Core/Contracts/", "Game.Godot/",
    "Tests.Godot/", "Game.Core.Tests/", "docs/gdd/", "docs/adr/", "docs/verification/", "knowledge/policies/",
    "docs/workflows/chapter3-source-set.json",
)
MATERIALIZE_SUFFIXES = (".json", ".cs", ".tscn", ".tres", ".gd", ".md", ".txt", ".scn", ".csproj")
_FILTER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_CONTRACT_RE = re.compile(r"Game\.Core/Contracts/[A-Za-z0-9_./-]+\.cs")
_SCENE_RE = re.compile(r"(?:res://)?((?:Game\.Godot|Scenes|scenes)/[A-Za-z0-9_./-]+\.tscn)")
_GODOT_TEST_RE = re.compile(r"Tests\.Godot/[A-Za-z0-9_./-]+")
_REVISION_RE = re.compile(r"[0-9a-f]{40}")

_EVIDENCE_ALIASES = {
    "real_engine_input": "real_engine_input", "real-engine-input": "real_engine_input",
    "engine-input": "real_engine_input", "engine_input": "real_engine_input",
    "scene_method": "scene_method", "scene-method": "scene_method", "godot-gdunit": "scene_method",
    "gdunit": "scene_method", "scene": "scene_method", "runtime": "scene_method",
    "static_tscn_wiring": "static_tscn_wiring", "static-wiring": "static_tscn_wiring",
    "static_wiring": "static_tscn_wiring", "static-tscn-wiring": "static_tscn_wiring",
    "unit_deterministic": "unit_deterministic", "domain-xunit": "unit_deterministic",
    "domain-integration": "unit_deterministic", "xunit": "unit_deterministic", "unit": "unit_deterministic",
    "dotnet": "unit_deterministic", "domain": "unit_deterministic",
    "other_verification": "other_verification", "other-verification": "other_verification",
    "manual_independent": "manual_independent", "manual": "manual_independent",
    "manual-independent": "manual_independent",
}

_TASKMASTER_STATUS = {
    "pending": "pending", "todo": "pending", "deferred": "pending", "blocked": "pending",
    "cancelled": "pending", "in-progress": "in_progress", "in_progress": "in_progress",
    "review": "in_progress", "done": "done_in_taskmaster", "completed": "done_in_taskmaster",
}

INVARIANTS = {
    "read_only": True,
    "writes_performed": False,
    "pointers_advanced": False,
    "tasks_mutated": False,
    "catalog_mutated": False,
    "sources_mutated": False,
    "implicit_global_refresh_performed": False,
    "relation_implies_implementation": False,
    "partial_planning_implies_runtime_verified": False,
    "planned_counts_as_resource": False,
    "logs_indexed_as_repository_truth": False,
}
