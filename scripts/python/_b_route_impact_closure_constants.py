"""Governed impact closure constants."""

from __future__ import annotations

import re



SCHEMA = "newrouge.b-route-impact-closure.v1"
GRAPH_SCHEMA = "newrouge.b-route-impact-graph.v1"
MVG_SCHEMA = "newrouge.mvg-integration.v1"
CATALOG_SCHEMA = "newrouge.b-route-catalog.v1"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
TASKS_PATH = ".taskmaster/tasks/tasks.json"
VIEW_PATHS = (("back", ".taskmaster/tasks/tasks_back.json"), ("gameplay", ".taskmaster/tasks/tasks_gameplay.json"))
MANIFEST_DIR = "docs/testing/mvg"
CONTRACTS_DIR = "Game.Core/Contracts"
OPERATIONS_STORE = "logs/ci/b-route-operations"
LEGACY_PLANNING_DIRS = ("logs/ci/mvg-planning", "logs/ci/capability-planning")
PENDING_MARKERS = ("docs/planning/b-route/capability-apply.pending.json",
                   "docs/planning/semantic-topology/capability-apply.pending.json")

INVARIANT_FLAGS = {
    "impact_accounting_only": True,
    "implementation_completed": False,
    "runtime_verified": False,
    "task_status_mutated": False,
    "publish_pointer_mutated": False,
    "retired_flows_or_tests": False,
    "default_b_enabled": False,
}

ENTITY_KINDS = (
    "path", "contract", "scene_resource", "adapter", "test_infra", "test", "rule", "state", "command",
    "implementation_object", "part", "obligation", "requirement", "task", "flow", "capability",
    "other_verification", "manifest", "plan", "source_block",
)
PATH_KINDS = frozenset({"path", "contract", "scene_resource", "adapter", "test_infra"})
DEFINITION_KINDS = frozenset({"rule", "state", "command"})
LOCAL_ID_KINDS = frozenset({"implementation_object", "obligation", "part"})
OWNED_DEFINITION_KINDS = frozenset({"flow"}) | DEFINITION_KINDS
PART_KINDS = ("domain_rules", "csharp_adapter", "binding", "scene")
ROOT_ALIASES = {
    "path": "path", "file": "path", "contract": "contract", "scene": "scene_resource",
    "scene_resource": "scene_resource", "resource": "scene_resource", "adapter": "adapter",
    "test_infra": "test_infra", "infra": "test_infra", "rule": "rule", "state": "state",
    "command": "command", "flow": "flow", "task": "task", "test": "test", "requirement": "requirement",
    "req": "requirement", "impl": "implementation_object", "implementation_object": "implementation_object",
    "obligation": "obligation", "capability": "capability", "manifest": "manifest", "plan": "plan",
    "source_block": "source_block", "other_verification": "other_verification", "part": "part",
}
REPORTED_LISTS = (
    ("flow", "impacted_flows"),
    ("task", "impacted_tasks"),
    ("obligation", "impacted_obligations"),
    ("test", "impacted_tests"),
    ("requirement", "impacted_requirements"),
    ("other_verification", "other_verification_sinks"),
    ("implementation_object", "impacted_implementation_objects"),
)
REPORTED_KINDS = frozenset(kind for kind, _ in REPORTED_LISTS)
NONEMPTY_LISTS = ("impacted_flows", "impacted_tasks", "impacted_tests", "impacted_requirements",
                  "impacted_obligations")
OBL_LINK_KINDS = frozenset({"flow", "task", "test", "requirement"})
TEST_INFRA_PREFIXES = ("Tests.Godot/", "Game.Core.Tests/")
SCENE_SUFFIXES = (".tscn", ".tres", ".res", ".scn")
TASK_VOLATILE_FIELDS = frozenset({"status", "updatedAt", "updated_at", "createdAt", "created_at",
                                  "completedAt", "completed_at", "lastUpdated", "last_updated"})
KNOWN_PARTITION_PREFIXES = ("plan:", "manifest:", "task:", "path:")
FILTER_PARTITION = "filter:manifest_paths"
IDENTITY_FIELDS = ("category", "locator", "partition_keys", "raw_digest", "normalized_digest",
                   "normalization_mode", "codec_version")
FILE_MODES = frozenset({"raw_bytes", "absent_path"})
PROOF_VOLATILE_FIELDS = frozenset({"impact_proof_id", "metrics", "report_path", "status", "operation", "reused",
                                   "invalidated_partitions", "recomputed_partitions", "reused_partitions",
                                   "previous_impact_proof_id", "diagnostics", "reason_code"})
DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")
IDENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,199}")
LOOSE_IDENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/\-]{0,399}")
TASK_ID_RE = re.compile(r"[1-9][0-9]{0,9}")
RES_RE = re.compile(r"res://([A-Za-z0-9_./\-]+)")
NAMESPACE_RE = re.compile(r"^\s*namespace\s+([A-Za-z_][A-Za-z0-9_.]*)", re.MULTILINE)
SYMBOL_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]{0,299}")
INVALID_ARGUMENT_CODES = frozenset({"invalid_argument", "invalid_type", "invalid_enum", "unsafe_path",
                                    "path_unprovable"})
IMPL_PART = {"scene": "scene", "resource": "scene", "adapter": "csharp_adapter", "binding": "binding"}
STAGE4_OBL_PREFIX = "stage4:obl:v1|"
STAGE5_OBL_PREFIX = "stage5:obl:v1|"
TERMINAL_JOURNAL_STATES = frozenset({"completed", "complete", "committed", "published", "succeeded", "success",
                                     "done", "resolved", "compensated", "aborted", "rolled_back", "superseded",
                                     "closed"})
MAX_IMPORT_SCAN = 512

# Accounting-only edges: the downstream entity is reported as impacted but is not traversed further,
# so a Flow never pollutes unrelated Flows through a shared Requirement or responsible Task.
ACCOUNTING_EDGES = frozenset({"flow_requirement", "task_requirement", "definition_requirement", "flow_task",
                              "obligation_task"})
# Edges still followed (one hop, as sinks) from an accounting-only node.
ACCOUNTING_FOLLOW = frozenset({"requirement_other_verification", "requirement_non_task_sink",
                               "requirement_verification_sink", "task_implementation_object"})
