"""Read-only derived B-route Knowledge projection with planning/implementation/runtime identity.

The projection derives a ten-layer relation view (source -> Requirement -> Capability ->
Flow -> four-part -> Task -> contract -> scene -> obligation -> impact) from original
authorities and the committed B-route catalog chain. It keeps planning, implementation,
runtime and evidence-level dimensions separate, binds every result to an explicit
snapshot/branch/commit identity, and never writes any repository authority, Knowledge
publication pointer, Taskmaster file, or B-route record. Runtime reports under logs/**
are only resolved as explicit backlinks and are never indexed as repository truth.
The impact layer delegates to the Story 4.1 governed reverse impact closure.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

import _b_route_codec as codec
import _b_route_inventory as inventory
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_knowledge_projection_input_validation as _input_validation
import _b_route_knowledge_projection_reader_primitives as _reader_primitives
import _b_route_knowledge_projection_document_parsing as _document_parsing
import _b_route_knowledge_projection_git_authority as _git_authority
import _b_route_knowledge_projection_provenance as _provenance
import _b_route_knowledge_projection_record_references as _record_references
import _b_route_knowledge_projection_owned_authority as _owned_authority
import _b_route_knowledge_projection_catalog_scope_chain as _catalog_scope_chain
import _b_route_knowledge_projection_pending_journal_scan as _pending_journal_scan
import _b_route_knowledge_projection_local_recovery_inventory as _local_recovery_inventory
import _b_route_knowledge_projection_reopen_and_progress as _reopen_and_progress
import _b_route_knowledge_projection_receipt_admission as _receipt_admission
import _b_route_knowledge_projection_runtime_backlink_observation as _runtime_backlink_observation
import _b_route_knowledge_projection_graph_primitives as _graph_primitives
import _b_route_knowledge_projection_layer_graph as _layer_graph
import _b_route_knowledge_projection_runtime_credit as _runtime_credit
import _b_route_knowledge_projection_projection_conditions as _projection_conditions
import _b_route_knowledge_projection_impact_workspace as _impact_workspace
import _b_route_knowledge_projection_projection_boundary as _projection_boundary
import _b_route_knowledge_projection_projection_entry as _projection_entry
import _b_route_knowledge_projection_projection_report as _projection_report
import _b_route_knowledge_projection_workspace_file_reads as _workspace_file_reads

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

from _b_route_knowledge_projection_projection_constants import (
    SCHEMA_VERSION, VALID_MODES, WORKSPACE_TOPOLOGY_VIEWS, EVIDENCE_LEVELS, PLANNING_STATES,
    IMPLEMENTATION_STATES, RUNTIME_STATES, OBLIGATION_CLASSES, B_ROUTE_BASE, CATALOG_PATH,
    ORIGINS_PATH, DEFAULT_ORIGINS_PATH, RECORD_SCHEMAS, MVG_SCHEMA, RECEIPT_SCHEMA, RECOVERY_SCHEMA,
    SOURCE_SET_PATH, TOPOLOGY_BASE, SOURCE_BLOCKS_PATH, REQUIREMENT_PATHS, CAPABILITIES_PATH,
    TOPOLOGY_EDGES_PATH, TASK_FILES, MVG_MANIFEST_DIR, SOURCE_EXCLUSIONS_PATH, PROTECTED_POINTERS,
    PROTECTED_TREES, OPERATIONS_STORE, PENDING_MARKERS, LEGACY_PLANNING_DIRS, BOUNDED_JOURNAL_DIRS,
    REOPEN_ROOT, MVG_ACCEPTANCE_DIR, RUNTIME_DIR, KNOWLEDGE_PLANNING_DIR, MVG_PLANNING_DIR,
    RECOVERY_DIR, RESERVED_REPORT_PREFIXES, MAX_SCAN_FILES, MAX_RUNTIME_RUNS, MAX_IMPACT_ROOTS,
    MAX_MATERIALIZED_FILES, TERMINAL_JOURNAL_STATES, PARTIAL_JOB_STATUSES, NON_FLOW_DISPOSITIONS,
    UNRESOLVED_DISPOSITIONS, NON_FLOW_SINKS, LOGICAL_FOUR_PART, CUMULATIVE_SCOPES, SCOPED_SCOPES,
    MATERIALIZE_PREFIXES, MATERIALIZE_SUFFIXES, _FILTER_RE, _CONTRACT_RE, _SCENE_RE, _GODOT_TEST_RE,
    _REVISION_RE, _EVIDENCE_ALIASES, _TASKMASTER_STATUS, INVARIANTS,
)

def normalize_evidence_level(value: Any) -> str:
    return _input_validation.normalize_evidence_level(_OWNER, value)
_sha256 = _bind_child(_input_validation._sha256, _OWNER)

def _diag(
    code: codec.ReasonCode, stage: codec.Stage | None, entity: Any, expected: Any, actual: Any,
    resume_ref: str | None=None,
) -> dict[str, Any]:
    return _input_validation._diag(_OWNER, code, stage, entity, expected, actual, resume_ref)

def _invalid_argument(
    expected: Any, actual: Any, stage: codec.Stage=codec.Stage.TARGET,
    code: codec.ReasonCode=codec.ReasonCode.INVALID_ARGUMENT,
) -> codec.CodecError:
    return _input_validation._invalid_argument(_OWNER, expected, actual, stage, code)

def validate_mode(mode: Any) -> str:
    return _input_validation.validate_mode(_OWNER, mode)

def validate_filter(name: str, value: Any) -> str | None:
    return _input_validation.validate_filter(_OWNER, name, value)
_id = _bind_child(_input_validation._id, _OWNER)
_as_list = _bind_child(_reader_primitives._as_list, _OWNER)
_ids = _bind_child(_reader_primitives._ids, _OWNER)
_git = _bind_child(_reader_primitives._git, _OWNER)
_clean_rel = _bind_child(_reader_primitives._clean_rel, _OWNER)


class _WorkspaceReader:
    """Bounded working-tree reader guarded by canonical path and reparse checks.

    Reparse points and case aliases are recorded in ``unsafe`` so the caller can raise a
    blocking six-field diagnostic instead of silently treating the path as missing.
    """

    kind = "workspace"

    def __init__(self, root: Path, record: bool = True):
        self.root = root
        self.record = record
        self.digests: dict[str, str] = {}
        self.unsafe: dict[str, str] = {}

    def _path(self, rel: str) -> Path | None:
        return _workspace_file_reads._workspace_resolve_path(_OWNER, self, rel)

    def exists(self, rel: str) -> bool:
        path = self._path(rel)
        return bool(path is not None and path.is_file())

    def read(self, rel: str) -> bytes | None:
        return _workspace_file_reads._workspace_read_bytes(_OWNER, self, rel)

    def _entry_safe(self, rel: str, path: Path) -> bool:
        try:
            inventory.no_reparse(path)
        except ValueError as exc:
            self.unsafe.setdefault(rel, str(exc)[:200])
            return False
        return True

    def children(self, directory: str, limit: int = MAX_SCAN_FILES) -> tuple[list[str], list[str]]:
        """Return sorted (file names, directory names) of one level; reparse entries are recorded."""
        return _workspace_file_reads._workspace_list_children(_OWNER, self, directory, limit)

    def list(self, directory: str, pattern: str, limit: int = MAX_SCAN_FILES, *,
             newest_first: bool = False) -> list[str]:
        return _workspace_file_reads._workspace_match_files(_OWNER, self, directory, pattern, limit, newest_first)


class _GitReader:
    """Committed-tree reader bound to refs/heads/main; dirty edits are never visible."""

    kind = "git"

    def __init__(self, snapshot: Any):
        self.snapshot = snapshot
        self.paths = set(snapshot.paths)
        self.digests: dict[str, str] = {}
        self.unsafe: dict[str, str] = {}

    def exists(self, rel: str) -> bool:
        rel = _clean_rel(rel)
        return rel is not None and rel in self.paths

    def read(self, rel: str) -> bytes | None:
        rel = _clean_rel(rel)
        if rel is None or rel not in self.paths:
            return None
        try:
            data = self.snapshot.read_bytes(rel)
        except (OSError, subprocess.SubprocessError, ValueError):
            return None
        self.digests[rel] = _sha256(data)
        return data

    def list(self, directory: str, pattern: str, limit: int = MAX_SCAN_FILES, *,
             newest_first: bool = False) -> list[str]:
        prefix = directory.rstrip("/") + "/"
        result = [path for path in sorted(self.paths, reverse=newest_first)
                  if path.startswith(prefix) and fnmatch.fnmatchcase(path[len(prefix):], pattern)
                  and path[len(prefix):].count("/") == pattern.count("/")]
        return result[:limit]


class _Context:
    def __init__(self, root: Path, mode: str, reader: Any, logs_reader: _WorkspaceReader):
        self.root = root
        self.mode = mode
        self.reader = reader
        self.logs = logs_reader
        self.local = _WorkspaceReader(root, record=False)
        self.issues: list[dict[str, Any]] = []
        self.records: dict[str, dict[str, Any]] = {}
        self.values: dict[str, Any] = {}

    def issue(self, status: str, code: codec.ReasonCode, stage: codec.Stage | None, entity: Any,
              expected: Any, actual: Any, locator: str | None, *, resume_ref: str | None = None,
              blocking: bool = True, subject: dict[str, Any] | None = None) -> dict[str, Any]:
        entry = {
            "status": status,
            "blocking": blocking,
            "subject": subject,
            "original_locator": locator,
            "diagnostic": _diag(code, stage, entity, expected, actual, resume_ref or locator),
        }
        self.issues.append(entry)
        return entry

    def read_any(self, rel: str) -> bytes | None:
        rel = _clean_rel(rel)
        if rel is None:
            return None
        if rel.split("/", 1)[0] == "logs":
            return self.logs.read(rel)
        return self.reader.read(rel)

    def exists_any(self, rel: str) -> bool:
        rel = _clean_rel(rel)
        if rel is None:
            return False
        if rel.split("/", 1)[0] == "logs":
            return self.logs.exists(rel)
        return self.reader.exists(rel)

    def flush_unsafe(self) -> None:
        seen = {issue["original_locator"] for issue in self.issues
                if issue["diagnostic"]["reason_code"] == codec.ReasonCode.UNSAFE_PATH.value}
        for reader in (self.reader, self.logs, self.local):
            for rel, message in sorted(getattr(reader, "unsafe", {}).items()):
                if rel in seen:
                    continue
                seen.add(rel)
                self.issue("blocked", codec.ReasonCode.UNSAFE_PATH, codec.Stage.PATH, rel,
                           "regular path without symlink, junction, reparse point or case alias", message, rel)


class _Corrupt:
    def __repr__(self) -> str:
        return "<corrupt>"


_CORRUPT = _Corrupt()


def _strict_parse(
    ctx: _Context, raw: bytes | None, rel: str, *, blocking: bool=True, status: str='blocked',
    subject: dict[str, Any] | None=None,
) -> Any:
    """Strict JSON (UTF-8, no duplicate keys, no NaN/Infinity); failures emit a diagnostic."""
    return _document_parsing._strict_parse(_OWNER, ctx, raw, rel, blocking=blocking, status=status, subject=subject)


def _load_document(ctx: _Context, rel: str, *, blocking: bool=True, subject: dict[str, Any] | None=None) -> Any:
    return _document_parsing._load_document(_OWNER, ctx, rel, blocking=blocking, subject=subject)


def _validate_record(ctx: _Context, raw: bytes, path: str, entity: Any) -> bool:
    try:
        import _b_route_records as records
        result = records.validate_record(raw, path=path)
    except Exception as exc:  # pragma: no cover - validator dependency must fail closed
        ctx.issue("blocked", codec.ReasonCode.DEPENDENCY_UNAVAILABLE, codec.Stage.SCHEMA, entity or path,
                  "available FORMAL record validator", type(exc).__name__, path)
        return False
    if not result.ok:
        diag = result.diagnostic
        ctx.issue("blocked", diag.reason_code, diag.stage or codec.Stage.SCHEMA, entity or path,
                  diag.expected, diag.actual, path)
        return False
    return True


# ---------------------------------------------------------------------------
# Provenance and snapshot binding
# ---------------------------------------------------------------------------

_git_identity = _bind_child(_git_authority._git_identity, _OWNER)
_exclusion_rules = _bind_child(_git_authority._exclusion_rules, _OWNER)
_excluded = _bind_child(_git_authority._excluded, _OWNER)
_bind_provenance = _bind_child(_provenance._bind_provenance, _OWNER)

# ---------------------------------------------------------------------------
# B-route catalog chain
# ---------------------------------------------------------------------------

_resolve_ref = _bind_child(_record_references._resolve_ref, _OWNER)
_owned_files = _bind_child(_owned_authority._owned_files, _OWNER)
_walk_predecessor_receipts = _bind_child(_owned_authority._walk_predecessor_receipts, _OWNER)
_sealed_log_digests = _bind_child(_owned_authority._sealed_log_digests, _OWNER)

def _check_freshness(
    ctx: _Context, owned: list[Any], entity: str, locator: str, subject: dict[str, Any], *,
    sealed_logs: frozenset[tuple[str, str]]=frozenset(),
) -> bool:
    return _owned_authority._check_freshness(_OWNER, ctx, owned, entity, locator, subject, sealed_logs=sealed_logs)
_load_catalog_chain = _bind_child(_catalog_scope_chain._load_catalog_chain, _OWNER)

# ---------------------------------------------------------------------------
# Local recovery, pending journals and Chapter 6 reopen markers
# ---------------------------------------------------------------------------

def _pending_operations(ctx: _Context, committed_ops: frozenset[tuple[str, str]]=frozenset()) -> list[dict[str, Any]]:
    """Scan the real pending locations (bounded, never a recursive rglob)."""
    return _pending_journal_scan._pending_operations(_OWNER, ctx, committed_ops)
_transaction_ids = _bind_child(_local_recovery_inventory._transaction_ids, _OWNER)
_valid_registry = _bind_child(_local_recovery_inventory._valid_registry, _OWNER)
_read_outside = _bind_child(_local_recovery_inventory._read_outside, _OWNER)
_local_recovery = _bind_child(_local_recovery_inventory._local_recovery, _OWNER)
_reopen_markers = _bind_child(_reopen_and_progress._reopen_markers, _OWNER)
_planning_progress = _bind_child(_reopen_and_progress._planning_progress, _OWNER)

# ---------------------------------------------------------------------------
# Runtime evidence backlinks
# ---------------------------------------------------------------------------

def verify_receipt_seal(receipt: Any) -> bool:
    """Story 4.3/4.4 coverage-receipt.json canonical receipt_id seal."""
    return _receipt_admission.verify_receipt_seal(_OWNER, receipt)
_receipt_levels = _bind_child(_receipt_admission._receipt_levels, _OWNER)
_receipt_scope_kind = _bind_child(_receipt_admission._receipt_scope_kind, _OWNER)
_load_receipt = _bind_child(_receipt_admission._load_receipt, _OWNER)
_runtime_backlinks = _bind_child(_runtime_backlink_observation._runtime_backlinks, _OWNER)
_runtime_row_integrity = _bind_child(_runtime_backlink_observation._runtime_row_integrity, _OWNER)
_runtime_row_level = _bind_child(_runtime_backlink_observation._runtime_row_level, _OWNER)

# ---------------------------------------------------------------------------
# Layer construction
# ---------------------------------------------------------------------------

_node = _bind_child(_graph_primitives._node, _OWNER)
_rows = _bind_child(_graph_primitives._rows, _OWNER)
_task_rows = _bind_child(_graph_primitives._task_rows, _OWNER)

def _walk_strings(value: Any, sink: list[str], depth: int=0) -> None:
    return _graph_primitives._walk_strings(_OWNER, value, sink, depth)
_resource_refs = _bind_child(_graph_primitives._resource_refs, _OWNER)
_aggregate_implementation = _bind_child(_graph_primitives._aggregate_implementation, _OWNER)
_binding_planning_state = _bind_child(_graph_primitives._binding_planning_state, _OWNER)
_logical_four_part = _bind_child(_graph_primitives._logical_four_part, _OWNER)
_origin_tasks = _bind_child(_graph_primitives._origin_tasks, _OWNER)
_build_layers = _bind_child(_layer_graph._build_layers, _OWNER)
_flow_for = _bind_child(_layer_graph._flow_for, _OWNER)

_RANK = {"passed_cumulative_mvg": 6, "passed_flow_scope": 5, "passed_other_verification": 5, "workspace_only": 3,
         "failed": 2, "stale_revision": 1}
_credit_runtime = _bind_child(_runtime_credit._credit_runtime, _OWNER)

# ---------------------------------------------------------------------------
# Revocation (Chapter 6 reopen / durable stop-loss)
# ---------------------------------------------------------------------------

_durable_signals = _bind_child(_projection_conditions._durable_signals, _OWNER)
_apply_revocations = _bind_child(_projection_conditions._apply_revocations, _OWNER)

# ---------------------------------------------------------------------------
# Impact (Story 4.1 delegation)
# ---------------------------------------------------------------------------

_materialize_main = _bind_child(_impact_workspace._materialize_main, _OWNER)
_impact_roots = _bind_child(_impact_workspace._impact_roots, _OWNER)
_impact = _bind_child(_impact_workspace._impact, _OWNER)
_knowledge_boundary = _bind_child(_projection_boundary._knowledge_boundary, _OWNER)
_snapshot_digest = _bind_child(_projection_boundary._snapshot_digest, _OWNER)
_local_clear_boundary = _bind_child(_projection_boundary._local_clear_boundary, _OWNER)

def build_b_route_knowledge_projection(
    root: Path, *, mode: str='main', scope_id: str | None=None, flow_id: str | None=None,
    capability_id: str | None=None, task_id: str | None=None, compute_impact: bool=True,
) -> dict[str, Any]:
    """Build the read-only derived projection; raises CodecError only for invalid arguments."""
    return _projection_entry.build_b_route_knowledge_projection(_OWNER, root, mode=mode, scope_id=scope_id, flow_id=flow_id, capability_id=capability_id, task_id=task_id, compute_impact=compute_impact)


def identity_summary(root: Path, task_id: str | None=None) -> dict[str, Any]:
    """Cheap additive Knowledge identity; full projection only when B-route records exist."""
    return _projection_report.identity_summary(_OWNER, root, task_id)
_unsafe_report = _bind_child(_projection_report._unsafe_report, _OWNER)

def write_projection_report(root: Path, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write an optional report strictly under logs/** without touching publication pointers or live state."""
    return _projection_report.write_projection_report(_OWNER, root, report_rel, payload)


def _projected_binding_task_mappings(binding):
    return _as_list(binding.get("task_mappings"))
