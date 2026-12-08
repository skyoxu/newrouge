"""Governed Chapter 4 production contract and four-part binding refinement owner.

Refines committed 3B definitions and 3C/4 bindings into production commands
(preconditions/postconditions/invariants), read-only state and single state
owner, thin C# adapter dependencies/lifecycle, control-to-object/resource
bindings, scene entry/return, UI slice / human-owned zone boundaries, and test
obligations. Publishes immutable stage=4 bindings and updated task-origins via
the shared _b_route_commit protocol (catalog.v1.json last).

Explicit contract/overlay updates run only under writer_boundary through a
raw-byte base64 journal (public-sync-journal.json + public-sync.pending.json)
without ever feeding raw source/markdown files to JSON create_journal.
Never mutates old plans, never alters the conserved 3C/4 task_id set, never
drops other plans' references on shared Tasks, and never sets readiness,
runtime_verified, or default_b_enabled to true.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import base64
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from dataclasses import replace
import datetime as dt
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_operation_scope as op_scope
import _b_route_protection as protection
import _b_route_records as records
import _b_route_task_compilation as task_compilation
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_chapter4_binding_common as _common
import _b_route_chapter4_binding_public_sync_journal as _public_sync_journal
import _b_route_chapter4_binding_public_sync_apply as _public_sync_apply
import _b_route_chapter4_binding_public_sync_cleanup as _public_sync_cleanup
import _b_route_chapter4_binding_contract_syntax as _contract_syntax
import _b_route_chapter4_binding_asset_content as _asset_content
import _b_route_chapter4_binding_public_sync_contracts as _public_sync_contracts
import _b_route_chapter4_binding_semantics as _semantics
import _b_route_chapter4_binding_build_inputs as _build_inputs
import _b_route_chapter4_binding_triplet_refs as _triplet_refs
import _b_route_chapter4_binding_public_sync_prepare as _public_sync_prepare
import _b_route_chapter4_binding_stage4_ui as _stage4_ui
import _b_route_chapter4_binding_stage4_plan as _stage4_plan
import _b_route_chapter4_binding_stage4_assembly as _stage4_assembly
import _b_route_chapter4_binding_build_records as _build_records
import _b_route_chapter4_binding_build as _build
import _b_route_chapter4_binding_reserve as _reserve
import _b_route_chapter4_binding_inspect_targets as _inspect_targets
import _b_route_chapter4_binding_commit_context as _commit_context
import _b_route_chapter4_binding_observations as _observations

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import check_task_contract_refs
import validate_contracts
import validate_overlay_execution

_SC_DIR = Path(__file__).resolve().parents[1] / "sc"
if str(_SC_DIR) not in sys.path:
    sys.path.insert(0, str(_SC_DIR))
import _overlay_generator_markdown_patch as overlay_patch

from _b_route_chapter4_binding_constants import (
    REQUEST_SCHEMA, OPERATION_SCHEMA, PRODUCER, PUBLIC_SYNC_SCHEMA, PUBLIC_SYNC_PENDING_SCHEMA,
    STAGE4_SEMANTICS_SCHEMA, PREVIEW_SCHEMA, EVENTS_BASE, FLAGS, TRIPLET, TRIPLET_SCHEMAS,
    PART_KINDS, REQUIRED_HUMAN_ZONES, REQUIRED_LATER_CHECKS, STAGE4_LIFECYCLE_PREFIX,
    STAGE4_PART_PREFIX, STAGE4_UI_PREFIX, STAGE4_OBL_PREFIX, _FILE_ID_RE, _WIN_RESERVED,
    _OVERLAY_PATH_RE, _CONST_NAME_RE, _FAKE_NODE_RE,
)


def _checkpoint(name: str) -> None:
    """Fault-test seam only; no environment switch or production skip path."""


def _fail(
    code: codec.ReasonCode,
    expected: Any,
    actual: Any,
    *,
    entity_id: str | None=None,
    resume_ref: str | None=None,
    stage: codec.Stage=codec.Stage.BUNDLE,
    return_stage: str | None=None,
) -> None:
    return _common._fail(_OWNER, code, expected, actual, entity_id=entity_id, resume_ref=resume_ref, stage=stage, return_stage=return_stage)


def _require(
    condition: Any,
    expected: Any,
    actual: Any,
    code: codec.ReasonCode=codec.ReasonCode.CONFLICT,
    *,
    entity_id: str | None=None,
    resume_ref: str | None=None,
    stage: codec.Stage=codec.Stage.BUNDLE,
    return_stage: str | None=None,
) -> None:
    return _common._require(_OWNER, condition, expected, actual, code, entity_id=entity_id, resume_ref=resume_ref, stage=stage, return_stage=return_stage)


def extract_mismatch_attribution(diagnostic: dict[str, Any]) -> dict[str, Any] | None:
    """Extract return_stage (3A|3B|3C|4) and offending entity from a 6-field Diagnostic dict."""
    return _common.extract_mismatch_attribution(_OWNER, diagnostic)
_validate_file_id = _bind_child(_common._validate_file_id, _OWNER)
_compact_json = _bind_child(_common._compact_json, _OWNER)
_encode_b64 = _bind_child(_common._encode_b64, _OWNER)
_decode_b64 = _bind_child(_common._decode_b64, _OWNER)

def _read_bytes(root: Path, relative: str, *, optional: bool=False) -> bytes | None:
    return _common._read_bytes(_OWNER, root, relative, optional=optional)
_events_path = _bind_child(_common._events_path, _OWNER)

def append_event(root: Path, operation_id: str, stage: str, status: str, detail: dict[str, Any] | None=None) -> str:
    """Append one deterministic JSONL audit event under logs/ci/b-route-chapter4-binding/<op>/events.jsonl."""
    return _common.append_event(_OWNER, root, operation_id, stage, status, detail)


def public_sync_paths(operation_id: str) -> tuple[str, str]:
    """Return repository-relative POSIX paths for raw-byte public sync journal and pending marker."""
    home = journal._operation_ref(operation_id).rsplit("/", 1)[0]
    return home + "/public-sync-journal.json", home + "/public-sync.pending.json"
_seal_public_sync_journal = _bind_child(_public_sync_journal._seal_public_sync_journal, _OWNER)
_validate_public_sync_entries = _bind_child(_public_sync_journal._validate_public_sync_entries, _OWNER)

def validate_public_sync_local(root: Path, envelope: dict[str, Any]) -> dict[str, Any] | None:
    """Validate optional local public-sync-journal.json and public-sync.pending.json."""
    return _public_sync_journal.validate_public_sync_local(_OWNER, root, envelope)


def public_sync_terminal_ok(root: Path, envelope: dict[str, Any], *, graph: dict[str, Any] | None = None) -> bool:
    """Return True only when public-sync.pending.json is absent and any journal is complete."""
    op_id = envelope["operation_id"]
    journal_rel, pending_rel = public_sync_paths(op_id)
    if graph is not None and "local_bytes" in graph:
        p_raw = graph["local_bytes"].get(pending_rel)
        j_raw = graph["local_bytes"].get(journal_rel)
    else:
        p_raw = _read_bytes(root, pending_rel, optional=True)
        j_raw = _read_bytes(root, journal_rel, optional=True)
    if p_raw is not None:
        return False
    has_changes = bool(envelope["frozen"]["refinement"]["has_public_changes"])
    if not has_changes:
        return j_raw is None
    if j_raw is None:
        return False
    doc = codec.strict_json_loads(j_raw)
    return type(doc) is dict and doc.get("phase") == "complete"
_atomic_write_raw = _bind_child(_public_sync_apply._atomic_write_raw, _OWNER)

def apply_public_sync(root: Path | str, *, operation_id: str, _lease_held: bool=False) -> dict[str, Any]:
    """Roll forward explicit raw-byte contract/overlay updates via public-sync-journal.json + .pending."""
    return _public_sync_apply.apply_public_sync(_OWNER, root, operation_id=operation_id, _lease_held=_lease_held)


def finalize_public_sync_cleanup(root: Path, envelope: dict[str, Any]) -> None:
    """Mark public-sync-journal.json complete and unlink public-sync.pending.json after commit publication."""
    return _public_sync_cleanup.finalize_public_sync_cleanup(_OWNER, root, envelope)


# ---------------------------------------------------------------------------
# C# BCL / Non-Empty DTO & Interface / Godot .tscn/.tres Verifiers
# ---------------------------------------------------------------------------
_strip_csharp_comments = _bind_child(_contract_syntax._strip_csharp_comments, _OWNER)
_extract_balanced_brace_body = _bind_child(_contract_syntax._extract_balanced_brace_body, _OWNER)
_body_has_non_const_member = _bind_child(_contract_syntax._body_has_non_const_member, _OWNER)
_check_no_empty_interfaces_or_dtos = _bind_child(_contract_syntax._check_no_empty_interfaces_or_dtos, _OWNER)
_validate_contract_source = _bind_child(_contract_syntax._validate_contract_source, _OWNER)
_strip_godot_text_comments = _bind_child(_asset_content._strip_godot_text_comments, _OWNER)
_verify_existing_asset_content = _bind_child(_asset_content._verify_existing_asset_content, _OWNER)
_merge_event_types_source = _bind_child(_public_sync_contracts._merge_event_types_source, _OWNER)

# ---------------------------------------------------------------------------
# Clean-Clone Stage-4 Semantics Extractor (Zero logs/ Dependency)
# ---------------------------------------------------------------------------
_parse_prefixed_json = _bind_child(_semantics._parse_prefixed_json, _OWNER)

def extract_stage4_semantics(plan: dict[str, Any], binding: dict[str, Any]) -> dict[str, Any]:
    """Parse complete Stage-4 implementation semantics directly from formal plan and binding records.

    Works on clean clones without any logs/ directory or local operation store.
    """
    return _semantics.extract_stage4_semantics(_OWNER, plan, binding)


# ---------------------------------------------------------------------------
# Snapshot & Triplet Sync Helpers
# ---------------------------------------------------------------------------


class Chapter4Snapshot:
    """Tracks raw non-triplet files and triplet definition projections before commit freeze."""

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
            "stable observed chapter4 input",
            name,
            codec.ReasonCode.INPUT_STALE,
        )
        self.files[name] = digest
        return raw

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
_load_triplet = _bind_child(_build_inputs._load_triplet, _OWNER)

def _apply_triplet_ref_sync(
    *,
    root: Path,
    triplet: dict[str, Any],
    sync_entries: list[dict[str, Any]],
    allowed_task_ids: set[int],
    allowed_events: set[str],
    binding_path: str,
    virtual_files: dict[str, bytes] | None=None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Sync contractRefs/overlay_refs/evidence_refs/additive acceptance while strictly forbidding weakening."""
    return _triplet_refs._apply_triplet_ref_sync(_OWNER, root=root, triplet=triplet, sync_entries=sync_entries, allowed_task_ids=allowed_task_ids, allowed_events=allowed_events, binding_path=binding_path, virtual_files=virtual_files)


def _prepare_public_sync_entries(*, root: Path, public_changes: dict[str, Any] | None, saved_public_sync: list[dict[str, Any]] | None=None) -> tuple[list[dict[str, Any]], dict[str, bytes], dict[str, str]]:
    """Validate explicit contract/overlay changes and compute deterministic raw-byte sync entries."""
    return _public_sync_prepare._prepare_public_sync_entries(_OWNER, root=root, public_changes=public_changes, saved_public_sync=saved_public_sync)


# ---------------------------------------------------------------------------
# Plan / UI / Dual-State / Four-Part Refinement Builder
# ---------------------------------------------------------------------------
_plan_ui_policy = _bind_child(_stage4_ui._plan_ui_policy, _OWNER)

def _check_source_alignment(root: Path, plan: dict[str, Any], prior_binding: dict[str, Any] | None=None) -> None:
    """Verify 3A source_identity and reject source_gap dispositions on plan requirements."""
    return _stage4_plan._check_source_alignment(_OWNER, root, plan, prior_binding)
_build_stage4_binding = _bind_child(_stage4_assembly._build_stage4_binding, _OWNER)
_build_updated_origins = _bind_child(_build_records._build_updated_origins, _OWNER)

def _collect_plan_authority_files(
    snapshot: Chapter4Snapshot,
    doc: dict[str, Any],
    *,
    exclude: set[str],
    carried_log_digests: dict[str, str] | None=None,
) -> None:
    return _build_records._collect_plan_authority_files(_OWNER, snapshot, doc, exclude=exclude, carried_log_digests=carried_log_digests)


def build(
    root: Path,
    request: dict[str, Any],
    *,
    allocations: dict[str, Any] | None=None,
    inventory_ops: list[dict[str, Any]] | None=None,
    read_operation_id: str | None=None,
    saved_public_sync: list[dict[str, Any]] | None=None,
    _held_scopes: set[str] | None=None,
) -> tuple[Chapter4Snapshot, dict[str, Any], dict[str, Any]]:
    """Revalidate committed 3B+3C/4, Story 3.3 B-route eligibility, and build frozen Stage-4 operation."""
    return _build.build(_OWNER, root, request, allocations=allocations, inventory_ops=inventory_ops, read_operation_id=read_operation_id, saved_public_sync=saved_public_sync, _held_scopes=_held_scopes)


# ---------------------------------------------------------------------------
# Public Lifecycle Operations (preview / prepare / reserve / inspect / commit hooks)
# ---------------------------------------------------------------------------


def _result(envelope: dict[str, Any], *, semantics: dict[str, Any] | None=None, event_log: str | None=None) -> dict[str, Any]:
    return _reserve._result(_OWNER, envelope, semantics=semantics, event_log=event_log)


def public(function):
    @wraps(function)
    def checked(root, *, operation_id, **kwargs):
        try:
            return function(root, operation_id=operation_id, **kwargs)
        except codec.CodecError as error:
            diagnostic = error.diagnostic
            if diagnostic.entity_id is None and type(operation_id) is str:
                diagnostic = replace(diagnostic, entity_id=operation_id)
            raise codec.CodecError(diagnostic) from error
        except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
            _fail(
                codec.ReasonCode.IDENTITY_UNPROVABLE,
                "complete governed chapter4 binding evidence",
                f"{type(error).__name__}: {error}",
                entity_id=operation_id if type(operation_id) is str else None,
            )

    return checked


@public
def preview(root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    """Pure read-only zero-write Chapter 4 refinement preview."""
    return _reserve.preview(_OWNER, root, operation_id=operation_id, request_ref=request_ref)


def _run(root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool=False) -> dict[str, Any]:
    return _reserve._run(_OWNER, root, operation_id, request_raw, reserve_only=reserve_only)


@public
def prepare(root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    return _reserve.prepare(_OWNER, root, operation_id=operation_id, request_ref=request_ref)


@public
def reserve(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    return _reserve.reserve(_OWNER, root, operation_id=operation_id)


@public
def inspect(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    """Read-only inspection of a prepared/reserved chapter4_binding operation."""
    return _inspect_targets.inspect(_OWNER, root, operation_id=operation_id)


@contextmanager
def commit_context(root: Path, *, operation_id: str, _held_scopes: set[str] | None = None):
    """Initial apply admission context for shared _b_route_commit.execute."""
    yield from _commit_context.commit_context(_OWNER, root, operation_id=operation_id, _held_scopes=_held_scopes)


def verify_saved(root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved operation envelope and public-sync state during unfinished commit/recover."""
    return _observations.verify_saved(_OWNER, root, envelope)


def verify_observations(root: Path, envelope: dict[str, Any], intent: dict[str, Any], *, facts, published: bool=False) -> None:
    """Verify frozen commit.json observations plus synced public files and sealed targets."""
    return _observations.verify_observations(_OWNER, root, envelope, intent, facts=facts, published=published)


def _resolve_stage4_task_origin(root: Path, task_id: int) -> dict[str, Any]:
    return task_resolver.resolve_task_origin(root, task_id)
