"""Observability constants."""

from __future__ import annotations

import re

_EXECUTION_FAULT_KEYWORDS = (
    "runner_crash",
    "runner_fault",
    "execution_fault",
    "process_exit",
    "exit_code",
    "timeout",
    "timed_out",
    "receipt_drift",
    "dispatch_failed",
    "subprocess_error",
    "stop_loss_active",
    "deterministic_stop_loss",
    "delegate_failed",
)

_ID_FILTER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")
_FS_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DISPATCH_FILE_RE = re.compile(r"^dispatch-(\d+)\.json$")

_CROSS_CLASS_PLANNING_SOURCES = (
    "planning_adoption",
    "planning_adoption_reuse",
    "apply_journal",
    "apply_idempotent_noop",
    "b-route-operations",
    "completed-recovery",
    "mvg-recovery",
    "capability-recovery",
    "apply-journal.json",
    "registry.json",
)
