"""Task compilation constants."""

from __future__ import annotations

import re
import _planning_apply_journal as journal

REQUEST_SCHEMA = journal.TASK_COMPILATION_REQUEST
OPERATION_SCHEMA = journal.TASK_COMPILATION_SCHEMA
PRODUCER = "task_compilation"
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
FLAGS = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}
EVENTS_BASE = "logs/ci/b-route-task-compilation"
_NG_RE = re.compile(r"^NG-(\d+)$")
_GM_RE = re.compile(r"^GM-(\d+)$")
_FILE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WIN_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
