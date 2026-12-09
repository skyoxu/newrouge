"""Governed 3C triplet compilation and binding producer using shared commit/journal.

Consumes a verified ok/stable Story 3.1 task-change preview plus explicit request,
revalidates 3A source audit proof (verify_current_proof), 3B committed adoption
(read_committed), optional protection/manifest anti-weakening and legacy A
chapter3-task-scope.json, compiles business views and master tasks via
compile_task_triplet/build_taskmaster_tasks and strict TaskJoinContext, allocates
permanent taskmaster_id/NG/GM identities ONLY during prepare, merges live Task
status inside the apply commit lock, and publishes catalog.v1.json last.
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import base64
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
import datetime as dt
from functools import wraps
import json
import os
from pathlib import Path
import re
from typing import Any

_SC_DIR = str(Path(__file__).resolve().parents[1] / "sc")
if _SC_DIR not in sys.path:
    sys.path.insert(0, _SC_DIR)

from _llm_review_tier import suggest_llm_review_tier_writeback
from _semantic_review_tier_support import build_triplet
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_protection as protection
import _b_route_records as records
import _b_route_source_audit as source_audit
import _b_route_sources as sources
import _b_route_task_preview as task_preview
import _planning_apply_journal as journal
import build_taskmaster_tasks
import chapter3_task_scope
import compile_task_triplet
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_task_compilation_invocation_diagnostics as _invocation_diagnostics
import _b_route_task_compilation_live_triplet_merge as _live_triplet_merge
import _b_route_task_compilation_preview_comparison as _preview_comparison
import _b_route_task_compilation_triplet_inventory as _triplet_inventory
import _b_route_task_compilation_allocation_entry as _allocation_entry
import _b_route_task_compilation_view_compilation_entry as _view_compilation_entry
import _b_route_task_compilation_formal_binding as _formal_binding
import _b_route_task_compilation_build_entry as _build_entry
import _b_route_task_compilation_compilation_results as _compilation_results
import _b_route_task_compilation_compilation_inspection as _compilation_inspection
import _b_route_task_compilation_commit_verification as _commit_verification

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

from _b_route_task_compilation_constants import (
    REQUEST_SCHEMA, OPERATION_SCHEMA, PRODUCER, TRIPLET, TRIPLET_SCHEMAS, FLAGS, EVENTS_BASE,
    _NG_RE, _GM_RE, _FILE_ID_RE, _WIN_RESERVED,
)


def _fail(
    code: codec.ReasonCode, expected: Any, actual: Any, *, operation_id: str | None=None,
    resume_ref: str | None=None, stage: codec.Stage=codec.Stage.BUNDLE,
) -> None:
    return _invocation_diagnostics._fail(_OWNER, code, expected, actual, operation_id=operation_id, resume_ref=resume_ref, stage=stage)


def _require(
    condition: Any, expected: Any, actual: Any, code: codec.ReasonCode=codec.ReasonCode.CONFLICT,
    *, operation_id: str | None=None, resume_ref: str | None=None,
    stage: codec.Stage=codec.Stage.BUNDLE,
) -> None:
    return _invocation_diagnostics._require(_OWNER, condition, expected, actual, code, operation_id=operation_id, resume_ref=resume_ref, stage=stage)
_validate_file_id = _bind_child(_invocation_diagnostics._validate_file_id, _OWNER)
_events_path = _bind_child(_invocation_diagnostics._events_path, _OWNER)

def append_event(root: Path, operation_id: str, stage: str, status: str, detail: dict[str, Any] | None=None) -> str:
    """Append one deterministic JSONL audit event under logs/ci/b-route-task-compilation/<op>/events.jsonl."""
    return _invocation_diagnostics.append_event(_OWNER, root, operation_id, stage, status, detail)
_dedupe_owned_refs = _bind_child(_invocation_diagnostics._dedupe_owned_refs, _OWNER)

def _read_bytes(root: Path, relative: str, *, optional: bool=False) -> bytes | None:
    return _invocation_diagnostics._read_bytes(_OWNER, root, relative, optional=optional)


class CompilationSnapshot:
    """Tracks non-triplet raw digests and triplet definition projections before apply freeze."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.files: dict[str, str | None] = {}
        self.triplet_projections: dict[str, str] = {}
        self.directories: dict[str, list[str]] = {}
        self.native_capture = None

    def read(self, name: str, *, optional: bool = False) -> bytes | None:
        raw = _read_bytes(self.root, name, optional=optional)
        digest = codec.raw_digest(raw) if raw is not None else None
        if name.casefold() in {p.casefold() for p in TRIPLET.values()}:
            _require(raw is not None, "existing Taskmaster triplet file", name, codec.ReasonCode.FILE_NOT_FOUND)
            proj = records.task_document_digest(name, raw)
            _require(
                name not in self.triplet_projections or self.triplet_projections[name] == proj,
                "stable Taskmaster triplet projection",
                name,
                codec.ReasonCode.INPUT_STALE,
            )
            self.triplet_projections[name] = proj
            return raw
        _require(
            name not in self.files or self.files[name] == digest,
            "stable observed compilation input",
            name,
            codec.ReasonCode.INPUT_STALE,
        )
        self.files[name] = digest
        return raw

    def ref(self, ref: dict[str, Any]) -> Any:
        _require(
            type(ref) is dict and set(ref) == {"path", "schema_version", "raw_digest"},
            "complete raw-bound reference",
            ref,
            codec.ReasonCode.INVALID_REFERENCE,
        )
        raw = self.read(ref["path"])
        _require(
            codec.raw_digest(raw) == ref["raw_digest"],
            ref["raw_digest"],
            ref["path"],
            codec.ReasonCode.DIGEST_MISMATCH,
        )
        if ref["schema_version"] == "raw.bytes.v1":
            return raw
        value = codec.strict_json_loads(raw)
        _require(
            type(value) is dict and value.get("schema_version") == ref["schema_version"],
            ref["schema_version"],
            ref["path"],
            codec.ReasonCode.SCHEMA_MISMATCH,
        )
        return value

    def verify(self) -> None:
        for name, expected in list(self.files.items()):
            raw = _read_bytes(self.root, name, optional=True)
            actual = codec.raw_digest(raw) if raw is not None else None
            _require(actual == expected, expected, name, codec.ReasonCode.INPUT_STALE)
        docs = {}
        for key, path in TRIPLET.items():
            if path in self.triplet_projections:
                raw = _read_bytes(self.root, path)
                actual_proj = records.task_document_digest(path, raw)
                _require(
                    actual_proj == self.triplet_projections[path],
                    self.triplet_projections[path],
                    actual_proj,
                    codec.ReasonCode.INPUT_STALE,
                    resume_ref=path,
                )
                docs[key] = codec.strict_json_loads(raw)
        if len(docs) == 3:
            records.TaskJoinContext(**docs).indexes()
_merge_subtask_statuses = _bind_child(_live_triplet_merge._merge_subtask_statuses, _OWNER)

def merge_live_triplet_payload(path: str, live_before_raw: bytes, frozen_after_payload: Any) -> Any:
    """Merge live Task and direct subtask status into a compiled triplet payload without changing definitions."""
    return _live_triplet_merge.merge_live_triplet_payload(_OWNER, path, live_before_raw, frozen_after_payload)


def merge_live_triplet_bytes(path: str, live_before_raw: bytes, frozen_after_payload: Any) -> bytes:
    """Deterministically serialize merged triplet bytes and prove exact projection invariance."""
    return _live_triplet_merge.merge_live_triplet_bytes(_OWNER, path, live_before_raw, frozen_after_payload)
_preview_digest_of = _bind_child(_preview_comparison._preview_digest_of, _OWNER)
_strip_preview_status = _bind_child(_preview_comparison._strip_preview_status, _OWNER)
_verify_preview_equivalence = _bind_child(_preview_comparison._verify_preview_equivalence, _OWNER)

def _check_chapter3_task_scope(
    root: Path, *, view_deltas: dict[str, list[dict[str, Any]]], allocations: dict[str, Any],
    snapshot: CompilationSnapshot | None=None,
) -> None:
    return _triplet_inventory._check_chapter3_task_scope(_OWNER, root, view_deltas=view_deltas, allocations=allocations, snapshot=snapshot)
_load_triplet = _bind_child(_triplet_inventory._load_triplet, _OWNER)

def _allocate_permanent_ids(
    *, triplet: dict[str, Any], view_deltas: dict[str, list[dict[str, Any]]],
    inventory_ops: list[dict[str, Any]], operation_id: str,
    existing_allocations: dict[str, Any] | None=None,
) -> tuple[dict[str, dict[str, Any]], int]:
    """Allocate permanent taskmaster_id (max+1) and NG/GM business IDs only in prepare."""
    return _allocation_entry._allocate_permanent_ids(_OWNER, triplet=triplet, view_deltas=view_deltas, inventory_ops=inventory_ops, operation_id=operation_id, existing_allocations=existing_allocations)
_compile_views_and_master = _bind_child(_view_compilation_entry._compile_views_and_master, _OWNER)
_compile_binding_and_origins = _bind_child(_formal_binding._compile_binding_and_origins, _OWNER)
_collect_plan_authority_files = _bind_child(_formal_binding._collect_plan_authority_files, _OWNER)

def build(
    root: Path, request: dict[str, Any], *, allocations: dict[str, Any] | None=None,
    inventory_ops: list[dict[str, Any]] | None=None,
) -> tuple[CompilationSnapshot, dict[str, Any]]:
    """Revalidate 3A/3B/3.1/protection/manifest and deterministically build the frozen operation."""
    return _build_entry.build(_OWNER, root, request, allocations=allocations, inventory_ops=inventory_ops)


def _result(envelope: dict[str, Any], *, event_log: str | None=None) -> dict[str, Any]:
    return _compilation_results._result(_OWNER, envelope, event_log=event_log)


def public(function):
    return _compilation_results.public(_OWNER, function)


def _run(root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool=False) -> dict[str, Any]:
    return _compilation_results._run(_OWNER, root, operation_id, request_raw, reserve_only=reserve_only)


@public
def prepare(root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    return _compilation_results.prepare(_OWNER, root, operation_id=operation_id, request_ref=request_ref)


@public
def reserve(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    return _compilation_results.reserve(_OWNER, root, operation_id=operation_id)


@public
def inspect(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    """Read-only inspection of a prepared/reserved task compilation operation."""
    return _compilation_inspection.inspect(_OWNER, root, operation_id=operation_id)


@contextmanager
def commit_context(root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute."""
    yield from _commit_verification.commit_context(_OWNER, root, operation_id=operation_id)


def verify_saved(root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved request inputs and 3A current proof during unfinished apply/verify/publish/recover."""
    return _commit_verification.verify_saved(_OWNER, root, envelope)


def verify_observations(root: Path, envelope: dict[str, Any], intent: dict[str, Any], *, facts, published: bool=False) -> None:
    """Verify frozen commit.json observations; after commit.json freeze, ANY triplet edit blocks."""
    return _commit_verification.verify_observations(_OWNER, root, envelope, intent, facts=facts, published=published)
