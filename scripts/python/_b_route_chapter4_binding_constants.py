"""Chapter4 binding constants."""

from __future__ import annotations

import re
import _planning_apply_journal as journal

REQUEST_SCHEMA = journal.CHAPTER4_BINDING_REQUEST
OPERATION_SCHEMA = journal.CHAPTER4_BINDING_SCHEMA
PRODUCER = "chapter4_binding"
PUBLIC_SYNC_SCHEMA = "newrouge.b-route-chapter4-public-sync.v1"
PUBLIC_SYNC_PENDING_SCHEMA = "newrouge.b-route-chapter4-public-sync.v1.pending"
STAGE4_SEMANTICS_SCHEMA = "newrouge.b-route-stage4-semantics.v1"
PREVIEW_SCHEMA = "newrouge.b-route-chapter4-binding-preview.v1"
EVENTS_BASE = "logs/ci/b-route-chapter4-binding"

FLAGS = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}

TRIPLET = {
    "master": ".taskmaster/tasks/tasks.json",
    "back": ".taskmaster/tasks/tasks_back.json",
    "gameplay": ".taskmaster/tasks/tasks_gameplay.json",
}
TRIPLET_SCHEMAS = {
    ".taskmaster/tasks/tasks.json": "newrouge.taskmaster-master.v1",
    ".taskmaster/tasks/tasks_back.json": "newrouge.taskmaster-back.v1",
    ".taskmaster/tasks/tasks_gameplay.json": "newrouge.taskmaster-gameplay.v1",
}

PART_KINDS = ("domain_rules", "csharp_adapter", "binding", "scene")
REQUIRED_HUMAN_ZONES = ("layout", "art", "animation")
REQUIRED_LATER_CHECKS: dict[str, tuple[str, ...]] = {
    "command": ("type", "compile"),
    "read_only_state": ("type", "compile"),
    "adapter": ("type", "compile", "binding"),
    "binding": ("type", "compile", "binding"),
    "scene": ("binding", "engine"),
    "resource": ("type", "binding"),
}

STAGE4_LIFECYCLE_PREFIX = "stage4:v1|"
STAGE4_PART_PREFIX = "stage4:part:v1|"
STAGE4_UI_PREFIX = "stage4:ui:v1|"
STAGE4_OBL_PREFIX = "stage4:obl:v1|"

_FILE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WIN_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
_OVERLAY_PATH_RE = re.compile(r"^docs/architecture/overlays/[A-Za-z0-9._-]+/08/[^/]+\.md$")
_CONST_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_FAKE_NODE_RE = re.compile(r"(?:FAKE_NODE|PLACEHOLDER_NODE|TODO_FAKE_SCENE|DUMMY_NODE)", re.IGNORECASE)
