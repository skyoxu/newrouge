"""Governed Stage-5 MVG obligations or legal other_verification binding owner.

Consumes a committed 3B plan and Stage-4/5 binding, verifies every conserved
Task via Story 3.3 resolve_task_origin (route="B") and validates the candidate
Stage-5 binding through Story 3.5 resolve_input_set (single-slot candidate
replacement plus pre-sync support). Enforces:
- Conservation of the Stage-4 task_id set, four parts, implementation_objects,
  and STAGE4_OBL_PREFIX tags (preventing false return_stage="4" drift).
- Valid MVG manifest binding (raw_digest, manifest_sha256, status-decoupled
  validation, and optional update_mvg_baseline reviewed delta synced via raw-byte
  base64 public-sync-journal.json + public-sync.pending.json) for any Flow,
  handoff/integration/regression owner, or Flow-impacted Task.
- Strict formal subset discipline: binding.obligations[].requirement_ids and
  flow_ids stay subsets of plan.requirements and covered catalog.definition_owners;
  non-catalog cumulative regression flows and out_of_scope_future flows are
  recorded in STAGE5_OBL_PREFIX plus manifest_refs/test_ids without triggering
  MAPPING_MISMATCH.
- Legal non-Flow exemption ONLY when 3B applicability rationale,
  adoption_proof_refs, genuine other_verification_refs, InputSet, and proven
  zero Flow impact all hold; blocks labels, empty/N/A, source_gap, or deleted
  verification evidence.
- Flow impact analysis and conservative expansion (existing_required,
  current_new, out_of_scope_future) without waiting for Epic 4, rejecting
  narrowing, forced future implementation, or unprovable impact.
- Role-aware handoff and dependency checks (producer / consumer /
  integration_only_owner) without requiring runtime APIs from integration-only
  owners or introducing self-locks, preserving prerequisites, and distinguishing
  legal unimplemented (planned / non-done) from missing definitions.
- Shared deduplication along unique requirement_verification,
  (requirement_id, flow_id), and dedup keys; old done never covers new
  obligations or planned tests (requires_reverification=true without copying
  Task status into formal authority); reducing/retiring obligations requires a
  valid specification authority_ref and reviewed rationale.
- Publication via shared _b_route_commit (monotonic binding_revision,
  multi-plan preservation on shared Tasks, catalog.v1.json last), compatible
  with Story 2.8 compensation, with readiness=false, runtime_verified=false,
  and default_b_enabled=false always.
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
import json
from pathlib import Path
import re
from typing import Any

import _b_route_chapter4_binding as ch4_binding
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_input_set as input_set
import _b_route_operation_scope as op_scope
import _b_route_preflight as preflight
import _b_route_protection as protection
import _b_route_record_owners as record_owners
import _b_route_records as records
import _b_route_task_resolver as task_resolver
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_stage5_obligations_diagnostics as _diagnostics
import _b_route_stage5_obligations_payload_bytes as _payload_bytes
import _b_route_stage5_obligations_events as _events
import _b_route_stage5_obligations_public_sync_receipt as _public_sync_receipt
import _b_route_stage5_obligations_public_sync_disk as _public_sync_disk
import _b_route_stage5_obligations_public_sync_apply as _public_sync_apply
import _b_route_stage5_obligations_public_sync_cleanup as _public_sync_cleanup
import _b_route_stage5_obligations_stage5_semantics as _stage5_semantics
import _b_route_stage5_obligations_snapshot as _snapshot
import _b_route_stage5_obligations_verified_refs as _verified_refs
import _b_route_stage5_obligations_retirement_authority as _retirement_authority
import _b_route_stage5_obligations_task_impact_paths as _task_impact_paths
import _b_route_stage5_obligations_build_entry as _build_entry
import _b_route_stage5_obligations_binding_operations as _binding_operations
import _b_route_stage5_obligations_reservation_entry as _reservation_entry
import _b_route_stage5_obligations_inspection_entry as _inspection_entry
import _b_route_stage5_obligations_commit_context as _commit_context
import _b_route_stage5_obligations_observations as _observations

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _chapter5_contract_bindings as contract_bindings
import _mvg_manifest as mvg_manifest
import _planning_apply_journal as journal
import update_mvg_baseline

REQUEST_SCHEMA = journal.STAGE5_OBLIGATIONS_REQUEST
OPERATION_SCHEMA = journal.STAGE5_OBLIGATIONS_SCHEMA
PRODUCER = "stage5_obligations"
PUBLIC_SYNC_SCHEMA = "newrouge.b-route-stage5-public-sync.v1"
PUBLIC_SYNC_PENDING_SCHEMA = "newrouge.b-route-stage5-public-sync.v1.pending"
STAGE5_SEMANTICS_SCHEMA = "newrouge.b-route-stage5-obligations-semantics.v1"
PREVIEW_SCHEMA = "newrouge.b-route-stage5-obligations-preview.v1"
EVENTS_BASE = "logs/ci/b-route-stage5-obligations"

STAGE5_OBL_PREFIX = "stage5:obl:v1|"
STAGE4_OBL_PREFIX = ch4_binding.STAGE4_OBL_PREFIX

FLAGS = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
}

TRIPLET = ch4_binding.TRIPLET

_FILE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WIN_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
_NA_VALUE_RE = re.compile(
    r"^(?:n/?a|none|null|tbd|todo|skip|exempt|not[-_ ]?applicable|-+|—+)$",
    re.IGNORECASE,
)
_OBL_CATEGORIES = ("existing_required", "current_new", "out_of_scope_future")


_checkpoint = _bind_child(_diagnostics._checkpoint, _OWNER)

def _fail(
    code: codec.ReasonCode, expected: Any, actual: Any, *, entity_id: str | None=None,
    resume_ref: str | None=None, stage: codec.Stage=codec.Stage.BUNDLE,
    return_stage: str | None=None,
) -> None:
    return _diagnostics._fail(_OWNER, code, expected, actual, entity_id=entity_id, resume_ref=resume_ref, stage=stage, return_stage=return_stage)


def _require(
    condition: Any, expected: Any, actual: Any, code: codec.ReasonCode=codec.ReasonCode.CONFLICT,
    *, entity_id: str | None=None, resume_ref: str | None=None,
    stage: codec.Stage=codec.Stage.BUNDLE, return_stage: str | None=None,
) -> None:
    return _diagnostics._require(_OWNER, condition, expected, actual, code, entity_id=entity_id, resume_ref=resume_ref, stage=stage, return_stage=return_stage)


def extract_mismatch_attribution(diagnostic: dict[str, Any]) -> dict[str, Any] | None:
    """Extract return_stage (3A|3B|3C|4|5) and offending entity from a 6-field Diagnostic dict."""
    return _diagnostics.extract_mismatch_attribution(_OWNER, diagnostic)
_validate_file_id = _bind_child(_diagnostics._validate_file_id, _OWNER)
_compact_json = _bind_child(_payload_bytes._compact_json, _OWNER)
_encode_b64 = _bind_child(_payload_bytes._encode_b64, _OWNER)
_decode_b64 = _bind_child(_payload_bytes._decode_b64, _OWNER)

def _read_bytes(root: Path, relative: str, *, optional: bool=False) -> bytes | None:
    return _payload_bytes._read_bytes(_OWNER, root, relative, optional=optional)
_is_substantive_text = _bind_child(_payload_bytes._is_substantive_text, _OWNER)
_events_path = _bind_child(_events._events_path, _OWNER)

def append_event(root: Path, operation_id: str, stage: str, status: str, detail: dict[str, Any] | None=None) -> str:
    """Append one deterministic JSONL audit event under logs/ci/b-route-stage5-obligations/<op>/events.jsonl."""
    return _events.append_event(_OWNER, root, operation_id, stage, status, detail)


# ---------------------------------------------------------------------------
# Raw-Byte Public Sync Journal (MVG Manifest Deltas)
# ---------------------------------------------------------------------------


def public_sync_paths(operation_id: str) -> tuple[str, str]:
    """Return repository-relative POSIX paths for raw-byte public sync journal and pending marker."""
    return _public_sync_receipt.public_sync_paths(_OWNER, operation_id)
_seal_public_sync_journal = _bind_child(_public_sync_receipt._seal_public_sync_journal, _OWNER)
_validate_public_sync_entries = _bind_child(_public_sync_receipt._validate_public_sync_entries, _OWNER)

def validate_public_sync_local(root: Path, envelope: dict[str, Any]) -> dict[str, Any] | None:
    """Validate optional local public-sync-journal.json and public-sync.pending.json."""
    return _public_sync_receipt.validate_public_sync_local(_OWNER, root, envelope)


def public_sync_terminal_ok(root: Path, envelope: dict[str, Any], *, graph: dict[str, Any] | None=None) -> bool:
    """Return True only when public-sync.pending.json is absent and any journal is complete."""
    return _public_sync_receipt.public_sync_terminal_ok(_OWNER, root, envelope, graph=graph)
_atomic_write_raw = _bind_child(_public_sync_disk._atomic_write_raw, _OWNER)

def apply_public_sync(root: Path | str, *, operation_id: str, _lease_held: bool=False) -> dict[str, Any]:
    """Roll forward reviewed MVG manifest delta updates via public-sync-journal.json + .pending."""
    return _public_sync_apply.apply_public_sync(_OWNER, root, operation_id=operation_id, _lease_held=_lease_held)


def finalize_public_sync_cleanup(root: Path, envelope: dict[str, Any]) -> None:
    """Mark public-sync-journal.json complete and unlink public-sync.pending.json after commit publication."""
    return _public_sync_cleanup.finalize_public_sync_cleanup(_OWNER, root, envelope)


# ---------------------------------------------------------------------------
# Clean-Clone Stage-5 Semantics Extractor (Zero logs/ Dependency)
# ---------------------------------------------------------------------------
_split_stage4_suffix = _bind_child(_stage5_semantics._split_stage4_suffix, _OWNER)
_parse_stage5_obl_meta = _bind_child(_stage5_semantics._parse_stage5_obl_meta, _OWNER)

def extract_stage5_semantics(
    plan: dict[str, Any], binding: dict[str, Any], *,
    master_tasks: dict[int, dict[str, Any]] | None=None,
    manifests: dict[str, dict[str, Any]] | None=None,
) -> dict[str, Any]:
    """Parse Stage-5 obligations semantics directly from formal plan and binding records.

    Works on clean clones without any logs/ directory. Never writes or copies
    Task status into formal authority; optional master_tasks/manifests compute
    live read-only reverification status on the fly.
    """
    return _stage5_semantics.extract_stage5_semantics(_OWNER, plan, binding, master_tasks=master_tasks, manifests=manifests)


# ---------------------------------------------------------------------------
# Snapshot & Decoupled Manifest Helpers
# ---------------------------------------------------------------------------


class Stage5Snapshot(ch4_binding.Chapter4Snapshot):
    """Tracks raw non-triplet files and triplet definition projections before commit freeze."""


def _validate_manifest_decoupled(
    *, root: Path, manifest_rel: str, manifest_raw: bytes,
    master_tasks: dict[int, dict[str, Any]], entity_id: str,
    virtual_files: dict[str, bytes] | None=None,
) -> tuple[dict[str, Any], str]:
    return _snapshot._validate_manifest_decoupled(_OWNER, root=root, manifest_rel=manifest_rel, manifest_raw=manifest_raw, master_tasks=master_tasks, entity_id=entity_id, virtual_files=virtual_files)


def _verify_owned_ref(
    root: Path, ref: dict[str, Any], *, snapshot: Stage5Snapshot,
    virtual_files: dict[str, bytes] | None=None, entity_id: str | None=None,
    return_stage: str='5',
) -> list[tuple[str, bytes, str]]:
    """Verify OwnedRef syntax, file containment, locator semantics, and exact raw_digest."""
    return _verified_refs._verify_owned_ref(_OWNER, root, ref, snapshot=snapshot, virtual_files=virtual_files, entity_id=entity_id, return_stage=return_stage)
_validate_reviewed_authority_entry = _bind_child(_retirement_authority._validate_reviewed_authority_entry, _OWNER)

_REFS_SEGMENT_RE = re.compile(r"\bRefs\s*:\s*(.+)$", re.IGNORECASE)


def _collect_task_touched_paths(
    *, root: Path, prior_binding: dict[str, Any], triplet: dict[str, Any],
    conserved_task_ids: list[int], virtual_files: dict[str, bytes] | None=None,
) -> set[str]:
    """Extract repository-relative paths touched by conserved Tasks' objects, contractRefs, test_refs, and Refs:."""
    return _task_impact_paths._collect_task_touched_paths(_OWNER, root=root, prior_binding=prior_binding, triplet=triplet, conserved_task_ids=conserved_task_ids, virtual_files=virtual_files)


# ---------------------------------------------------------------------------
# Core Build & Verification Engine
# ---------------------------------------------------------------------------


def build(
    root: Path | str, request: dict[str, Any], *, allocations: dict[str, Any] | None=None,
    inventory_ops: list[dict[str, Any]] | None=None, read_operation_id: str | None=None,
    saved_public_sync: list[dict[str, Any]] | None=None, _held_scopes: set[str] | None=None,
) -> tuple[Stage5Snapshot, dict[str, Any], dict[str, Any]]:
    """Build and verify a complete Stage-5 obligations binding frozen operation."""
    return _build_entry.build(_OWNER, root, request, allocations=allocations, inventory_ops=inventory_ops, read_operation_id=read_operation_id, saved_public_sync=saved_public_sync, _held_scopes=_held_scopes)


# ---------------------------------------------------------------------------
# Public Lifecycle Operations (preview / prepare / reserve / inspect / commit hooks)
# ---------------------------------------------------------------------------


def _result(envelope: dict[str, Any], *, semantics: dict[str, Any] | None=None, event_log: str | None=None) -> dict[str, Any]:
    return _binding_operations._result(_OWNER, envelope, semantics=semantics, event_log=event_log)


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
                "complete governed stage5 obligations evidence",
                f"{type(error).__name__}: {error}",
                entity_id=operation_id if type(operation_id) is str else None,
            )

    return checked


@public
def preview(root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    """Pure read-only zero-write Stage-5 obligations preview."""
    return _binding_operations.preview(_OWNER, root, operation_id=operation_id, request_ref=request_ref)


def _run(root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool=False) -> dict[str, Any]:
    return _reservation_entry._run(_OWNER, root, operation_id, request_raw, reserve_only=reserve_only)


@public
def prepare(root: Path | str, *, operation_id: str, request_ref: str) -> dict[str, Any]:
    return _reservation_entry.prepare(_OWNER, root, operation_id=operation_id, request_ref=request_ref)


@public
def reserve(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    return _reservation_entry.reserve(_OWNER, root, operation_id=operation_id)


@public
def inspect(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    """Read-only inspection of a prepared/reserved stage5_obligations operation."""
    return _inspection_entry.inspect(_OWNER, root, operation_id=operation_id)


@contextmanager
def commit_context(root: Path, *, operation_id: str, _held_scopes: set[str] | None = None):
    """Initial apply admission context for shared _b_route_commit.execute."""
    yield from _commit_context.commit_context(_OWNER, root, operation_id=operation_id, _held_scopes=_held_scopes)


def verify_saved(root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved operation envelope and public-sync state during unfinished commit/recover."""
    return _commit_context.verify_saved(_OWNER, root, envelope)


def verify_observations(root: Path, envelope: dict[str, Any], intent: dict[str, Any], *, facts, published: bool=False) -> None:
    """Verify frozen commit.json observations plus synced manifest files and sealed targets."""
    return _observations.verify_observations(_OWNER, root, envelope, intent, facts=facts, published=published)


def _resolve_conserved_task_origin(root, task_id):
    return task_resolver.resolve_task_origin(root, task_id)
