"""Read-only mature Task protection candidates; never a policy or write permit.

Raw archives are original file bytes. Definitions exclude only actual Task and
direct subtask status fields. Master remains the sole Task status authority.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import _b_route_codec as codec
import _b_route_protection_protection_archived_membership as _protection_archived_membership
import _b_route_protection_protection_capture as _protection_capture
import _b_route_protection_protection_capture_output as _protection_capture_output
import _b_route_protection_protection_comparison as _protection_comparison
import _b_route_protection_protection_historical_archive as _protection_historical_archive
import _b_route_protection_protection_inventory_identity as _protection_inventory_identity
import _b_route_protection_protection_io_and_task_views as _protection_io_and_task_views
import _b_route_protection_protection_reference_closure as _protection_reference_closure
import _b_route_protection_protection_snapshot_cache as _protection_snapshot_cache
import _b_route_protection_protection_snapshot_materials as _protection_snapshot_materials
import _b_route_protection_protection_snapshot_validation as _protection_snapshot_validation
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_inventory as inventory
from _b_route_records import TaskJoinContext
from update_mvg_baseline import _weakens_baseline


SCHEMA = "newrouge.b-route-protection-snapshot.v3"
DEFAULT_EPICS = "_bmad-output/planning-artifacts/b-route/epics.md"
AUTHORIZATION = {
    "formal_protection_baseline": False,
    "frozen_a": False,
    "write": False,
    "policy_bootstrap": False,
    "target_projection_verified": False,
}
_INVENTORY_ENVELOPE = frozenset({
    "content_identity", "second_pass_identity", "drift", "collection", "stable",
    "adoptable", "status", "verification_limits",
})
_OPERATIONS = (
    ("implement", "scripts/python/run_single_task_chapter6_lane.py"),
    ("resume", "scripts/python/resume_task.py"),
    ("route", "scripts/python/chapter6_route.py"),
)


def _diagnostic(code: codec.ReasonCode, path: str | None, expected: Any,
                actual: Any, *, entity_id: str | None = None,
                stage: codec.Stage = codec.Stage.BUNDLE) -> dict:
    return _protection_io_and_task_views._diagnostic(
        _OWNER, code, path, expected, actual, entity_id=entity_id, stage=stage,
    )


def _fail(code: codec.ReasonCode, path: str | None, expected: Any,
          actual: Any, *, entity_id: str | None = None) -> None:
    return _protection_io_and_task_views._fail(_OWNER, code, path, expected, actual, entity_id=entity_id)
_json_bytes = _bind_child(_protection_io_and_task_views._json_bytes, _OWNER)
_same_json = _bind_child(_protection_io_and_task_views._same_json, _OWNER)
_read = _bind_child(_protection_io_and_task_views._read, _OWNER)
_checked_digest = _bind_child(_protection_io_and_task_views._checked_digest, _OWNER)
_task_shape = _bind_child(_protection_io_and_task_views._task_shape, _OWNER)


def task_definition_projection(task: Any) -> dict:
    """Copy a Task, excluding only its status and direct subtasks[].status."""
    return _protection_io_and_task_views.task_definition_projection(_OWNER, task)
_task_state = _bind_child(_protection_io_and_task_views._task_state, _OWNER)
_join = _bind_child(_protection_io_and_task_views._join, _OWNER)


def triplet_definition_projection(documents: Any) -> dict:
    """Project only real Task rows, preserving envelopes, unknowns and order."""
    return _protection_io_and_task_views.triplet_definition_projection(_OWNER, documents)
_inventory_rows = _bind_child(_protection_inventory_identity._inventory_rows, _OWNER)


_SNAPSHOT_CPU_CACHE: dict[tuple[str, str, str], tuple[dict, dict, tuple[tuple[str, str, int, str], ...]]] = {}
# Guards _SNAPSHOT_CPU_CACHE (atomic tuple replacement).
_PROTECTION_CACHE_LOCK = threading.RLock()
_inventory_identity = _bind_child(_protection_inventory_identity._inventory_identity, _OWNER)


class _ArchivedReferences:
    """Reuse Story 1.1's Task/locator rules with archive bytes and no disk fallback."""
    json = inventory.Snapshot.json
    reference = inventory.Snapshot.reference

    def __init__(self, raw_files: dict[str, bytes]):
        self.raw_files, self.references = raw_files, []
        self.requests, self.diagnostics = [], []

    def diagnostic(self, code: str, location: str, message: str, severity: str = "error") -> None:
        self.diagnostics.append({"code": code, "location": location, "message": message, "severity": severity})

    def read(self, path: str, _role: str, *, required: bool = True,
             evidence: bool = False) -> bytes | None:
        try:
            inventory.canonical_path(path, allow_logs=evidence)
        except ValueError:
            self.requests.append({"path": path, "required": required, "allowed": False, "available": False})
            return None
        data = self.raw_files.get(path)
        self.requests.append({"path": path, "required": required, "allowed": True, "available": data is not None})
        if data is None:
            self.diagnostic("missing-input", path, "Archived file is missing",
                            "error" if required else "warning")
        return data


def _reference_closure(documents: dict, report: dict, raw_files: dict[str, bytes],
                       reader: _ArchivedReferences | None = None) -> list:
    return _protection_reference_closure._reference_closure(_OWNER, documents, report, raw_files, reader)
_archive_closure = _bind_child(_protection_archived_membership._archive_closure, _OWNER)
_materials = _bind_child(_protection_snapshot_materials._materials, _OWNER)


@dataclass(frozen=True)
class ProtectionCapture:
    snapshot: dict
    inventory: dict
    raw_files: dict[str, bytes]
    root: Path
_historical = _bind_child(_protection_historical_archive._historical, _OWNER)


def collect_protection(root: Path, epics: str, *, historical_inventory: str | None = None,
                       between_reads: Callable[[], None] | None = None) -> ProtectionCapture:
    """Reuse Story 1.1, recollect its entire raw closure, then check it again.

    The observer has no project lock and never claims isolation or A eligibility.
    Invalid inventory still yields an honest candidate with its unresolved items.
    """
    return _protection_capture.collect_protection(
        _OWNER, root, epics, historical_inventory=historical_inventory, between_reads=between_reads,
    )


def create_run_directory(root: Path, run_id: str) -> Path:
    return _protection_capture_output.create_run_directory(_OWNER, root, run_id)
_output_relative_path = _bind_child(_protection_capture_output._output_relative_path, _OWNER)


def write_capture(output: Path, capture: ProtectionCapture) -> None:
    """Write only an already-created empty run; never overwrite any evidence."""
    return _protection_capture_output.write_capture(_OWNER, output, capture)
_verify_snapshot_raw_files = _bind_child(_protection_snapshot_validation._verify_snapshot_raw_files, _OWNER)
_verify_snapshot_history = _bind_child(_protection_snapshot_validation._verify_snapshot_history, _OWNER)
_verify_snapshot_uncached = _bind_child(_protection_snapshot_cache._verify_snapshot_uncached, _OWNER)


def _load_snapshot(
    root: Path,
    path: str,
    *,
    _readonly: bool = False,
    _observed_out: dict[str, bytes] | None = None,
) -> tuple[dict, dict, dict[str, bytes]]:
    return _protection_snapshot_cache._load_snapshot(
        _OWNER, root, path, _readonly=_readonly, _observed_out=_observed_out,
    )


def _verification_summary(snapshot_path: str, snapshot: dict | None = None) -> dict:
    return _protection_snapshot_cache._verification_summary(_OWNER, snapshot_path, snapshot)


def verify_protection(root: Path, snapshot_path: str) -> dict:
    """Rebuild from archived bytes, not from a snapshot's self-reported hashes."""
    return _protection_snapshot_cache.verify_protection(_OWNER, root, snapshot_path)
_changes = _bind_child(_protection_comparison._changes, _OWNER)
_manifest_changes = _bind_child(_protection_comparison._manifest_changes, _OWNER)


@dataclass(frozen=True)
class ProtectionComparison:
    current: ProtectionCapture
    report: dict


def compare_protection(root: Path, baseline_path: str, epics: str, *,
                       historical_inventory: str | None = None) -> ProtectionComparison:
    """Capture current state even if the old archive is corrupt; never restore it."""
    return _protection_comparison.compare_protection(
        _OWNER, root, baseline_path, epics, historical_inventory=historical_inventory,
    )
