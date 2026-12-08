"""Unified B-route Chapter 6 execution gate, verified scope leases, and write guards.

Responsibilities:
- Strict ASCII positive-integer task_id validation (rejects non-ASCII digits such as "¹").
- Reuse Story 3.7 detect_repo_b_route_presence (excluding docs/planning/b-route/schemas/**).
- Unified gate decision across CLI, direct Chapter 6 orchestrator, _mvg_obligations, and
  Code Map internal scripts:
  - Story 3.3 resolve_task_origin (B | A | explicit_not_enabled_a | blocked)
  - Story 3.5 resolve_input_set + guarded_input_set (business-scope leases only; never
    holding writer:planning during long model/test runs)
  - Story 3.6 committed stage="5" bindings (Flow with valid manifest & three obligation
    categories, OR zero-MVG-impact non-Flow with 3B applicability rationale,
    adoption_proof_refs, and live other_verification_refs; surfaces
    requires_chapter6_reverification=True for old done Tasks with new obligations/planned
    tests; rejects mvg:N/A labels or missing/stale manifests with return_stage="5")
  - Story 3.7 verify_b_route_chapter5_readiness (ok, fresh, closure_allowed,
    input_set_digest, applicable_set_digest, scope_ids)
  - Frozen A verification against policy.frozen_a_refs + original A Chapter 5 readiness +
    legacy _mvg_obligations; clean explicit_not_enabled_a passthrough.
- Parent-to-child lease reentrancy without Windows msvcrt.locking self-deadlock AND
  without trusting spoofed environment variables (cryptographic secret SHA-256 + safe
  contained receipt path + live owner_pid + OS non-blocking coordinator_lock probe on
  every claimed scope_id).
- Protected Taskmaster status writes (short scope_guard over tasks.json sole authority,
  verifying protection.task_definition_projection before == after) and test_refs sync guard.
- Deterministic JSONL observability events under logs/ci/.../chapter6-gate-events.jsonl.
- Invariants: runtime_verified=False and default_b_enabled=False unconditionally.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time
from typing import Any, Iterator
import uuid

import _b_route_chapter5_readiness as ch5_b
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _planning_apply_journal as journal
import _b_route_operation_leases as op_leases
import _b_route_operation_scope as op_scope
import _b_route_preflight as preflight
import _b_route_protection as protection
import _b_route_stage5_obligations as stage5_obls
import _b_route_task_resolver as task_resolver
from _mvg_capability_checkpoint import coordinator_lock
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_chapter6_gate_diagnostics as _diagnostics
import _b_route_chapter6_gate_task_id as _task_id
import _b_route_chapter6_gate_inspection_inputs as _inspection_inputs
import _b_route_chapter6_gate_pending_operations as _pending_operations
import _b_route_chapter6_gate_presence as _presence
import _b_route_chapter6_gate_blocked_payload as _blocked_payload
import _b_route_chapter6_gate_stage5_binding_basis as _stage5_binding_basis
import _b_route_chapter6_gate_gate_core as _gate_core
import _b_route_chapter6_gate_gate_entry as _gate_entry
import _b_route_chapter6_gate_process_lease_checks as _process_lease_checks
import _b_route_chapter6_gate_lease_receipt as _lease_receipt
import _b_route_chapter6_gate_disk_writes as _disk_writes
import _b_route_chapter6_gate_execution_context as _execution_context
import _b_route_chapter6_gate_status_write_admission as _status_write_admission
import _b_route_chapter6_gate_status_write_entry as _status_write_entry
import _b_route_chapter6_gate_guard_test_refs as _guard_test_refs
import _b_route_chapter6_gate_event_reports as _event_reports
import _b_route_chapter6_gate_internal_gate as _internal_gate
import _b_route_chapter6_gate_execution_boundary as _execution_boundary

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

from _b_route_chapter6_gate_authority_constants import (
    SCHEMA, EVENT_SCHEMA, LEASE_RECEIPT_SCHEMA, LEASE_DIR, DEFAULT_EVENTS_DIR, ENV_LEASE_PATH,
    ENV_LEASE_SECRET, STRICT_TASK_ID_RE, _DIGEST_RE, VALID_EVENT_KINDS, INVARIANT_FLAGS, STAGE_RANK,
)


class Chapter6GateBlockedError(codec.CodecError):
    """Raised when the unified Chapter 6 execution gate blocks execution or detects drift."""

    def __init__(self, gate_result: dict[str, Any]):
        self.gate_result = deepcopy(gate_result)
        diags = gate_result.get("diagnostics") or []
        if diags and isinstance(diags[0], dict):
            first = diags[0]
            try:
                rc = codec.ReasonCode(first["reason_code"])
            except Exception:
                rc = codec.ReasonCode.CONFLICT
            try:
                st = codec.Stage(first["stage"]) if first.get("stage") else codec.Stage.BUNDLE
            except Exception:
                st = codec.Stage.BUNDLE
            diag = codec.Diagnostic(
                rc,
                st,
                first.get("entity_id"),
                first.get("expected"),
                first.get("actual"),
                first.get("resume_ref"),
            )
        else:
            rstage = gate_result.get("return_stage") or "5"
            diag = codec.Diagnostic(
                codec.ReasonCode.CONFLICT,
                codec.Stage.BUNDLE,
                str(gate_result.get("task_id")) if gate_result.get("task_id") is not None else None,
                "valid Chapter 6 execution gate",
                {"reason": gate_result.get("reason") or "blocked", "return_stage": rstage},
                None,
            )
        super().__init__(diag)


def _diag(
    code: codec.ReasonCode, *, stage: codec.Stage=codec.Stage.BUNDLE, entity_id: str | None=None,
    expected: Any=None, actual: Any=None, resume_ref: str | None=None,
) -> dict[str, Any]:
    return _diagnostics._diag(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)


def _fail(
    code: codec.ReasonCode, *, stage: codec.Stage=codec.Stage.BUNDLE, entity_id: str | None=None,
    expected: Any=None, actual: Any=None, resume_ref: str | None=None,
) -> None:
    return _diagnostics._fail(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)
_earliest_stage = _bind_child(_diagnostics._earliest_stage, _OWNER)

def _extract_return_stage_from_diag(diag: dict[str, Any], default: str='5') -> str:
    return _diagnostics._extract_return_stage_from_diag(_OWNER, diag, default)


def parse_strict_task_id(raw: Any) -> int:
    """Validate strictly ASCII positive integer task_id (rejects non-ASCII digits like superscript 1)."""
    return _task_id.parse_strict_task_id(_OWNER, raw)
_preview_json = _bind_child(_inspection_inputs._preview_json, _OWNER)
_detect_task_na_labels = _bind_child(_inspection_inputs._detect_task_na_labels, _OWNER)
_has_legacy_pending_journals = _bind_child(_inspection_inputs._has_legacy_pending_journals, _OWNER)
_has_pending_b_route_operations = _bind_child(_pending_operations._has_pending_b_route_operations, _OWNER)

def detect_b_route_presence(root: Path | str, task_id: Any=None) -> dict[str, Any]:
    """Read-only zero-write detector of B-route governance, artifacts, pending markers, and lease env."""
    return _presence.detect_b_route_presence(_OWNER, root, task_id)


def _blocked_result(
    *, task_id: int | None, operation: str | None, consumer: str, lock_mode: str, route: str,
    reason_code: str, reason: str, return_stage: str, diagnostics: list[dict[str, Any]],
    started: float, route_required: str | None=None, extra: dict[str, Any] | None=None,
) -> dict[str, Any]:
    return _blocked_payload._blocked_result(_OWNER, task_id=task_id, operation=operation, consumer=consumer, lock_mode=lock_mode, route=route, reason_code=reason_code, reason=reason, return_stage=return_stage, diagnostics=diagnostics, started=started, route_required=route_required, extra=extra)
_check_orphan_b_readiness_markers = _bind_child(_blocked_payload._check_orphan_b_readiness_markers, _OWNER)
_validate_stage5_bindings_for_gate = _bind_child(_stage5_binding_basis._validate_stage5_bindings_for_gate, _OWNER)

def _evaluate_gate_core(
    root_path: Path, tid: int, *, operation: str | None, expected_input_set_digest: str | None,
    expected_input_set_snapshot: dict[str, Any] | None, consumer: str, lock_mode: str,
    check_legacy_a_obligations: bool, started: float, enforce_eligibility: bool=False,
    _preverified_iset: dict[str, Any] | None=None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    return _gate_core._evaluate_gate_core(_OWNER, root_path, tid, operation=operation, expected_input_set_digest=expected_input_set_digest, expected_input_set_snapshot=expected_input_set_snapshot, consumer=consumer, lock_mode=lock_mode, check_legacy_a_obligations=check_legacy_a_obligations, started=started, enforce_eligibility=enforce_eligibility, _preverified_iset=_preverified_iset)


def _evaluate_gate_core_inner(
    root_path: Path, tid: int, *, operation: str | None, expected_input_set_digest: str | None,
    expected_input_set_snapshot: dict[str, Any] | None, consumer: str, lock_mode: str,
    check_legacy_a_obligations: bool, started: float, enforce_eligibility: bool=False,
    _preverified_iset: dict[str, Any] | None=None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Core read-only gate evaluator returning (gate_result, live_input_set_or_None)."""
    return _gate_core._evaluate_gate_core_inner(_OWNER, root_path, tid, operation=operation, expected_input_set_digest=expected_input_set_digest, expected_input_set_snapshot=expected_input_set_snapshot, consumer=consumer, lock_mode=lock_mode, check_legacy_a_obligations=check_legacy_a_obligations, started=started, enforce_eligibility=enforce_eligibility, _preverified_iset=_preverified_iset)


def evaluate_chapter6_gate(
    root: Path | str, task_id: Any, *, operation: str | None=None,
    expected_input_set_digest: str | None=None,
    expected_input_set_snapshot: dict[str, Any] | None=None, consumer: str='chapter6',
    lock_mode: str='none', check_legacy_a_obligations: bool=True, enforce_eligibility: bool=False,
) -> dict[str, Any]:
    """Evaluate the unified Chapter 6 execution gate for one master Task ID."""
    return _gate_entry.evaluate_chapter6_gate(_OWNER, root, task_id, operation=operation, expected_input_set_digest=expected_input_set_digest, expected_input_set_snapshot=expected_input_set_snapshot, consumer=consumer, lock_mode=lock_mode, check_legacy_a_obligations=check_legacy_a_obligations, enforce_eligibility=enforce_eligibility)


# ---------------------------------------------------------------------------
# Parent-to-Child Verified Business-Scope Leases
# ---------------------------------------------------------------------------
_get_process_create_time = _bind_child(_process_lease_checks._get_process_create_time, _OWNER)
_is_pid_alive = _bind_child(_process_lease_checks._is_pid_alive, _OWNER)
_probe_scope_lock_is_held = _bind_child(_process_lease_checks._probe_scope_lock_is_held, _OWNER)
_verify_inherited_lease_receipt = _bind_child(_lease_receipt._verify_inherited_lease_receipt, _OWNER)
_atomic_write_json = _bind_child(_disk_writes._atomic_write_json, _OWNER)

@dataclass
class Chapter6ExecutionHandle:
    """Active handle yielded by guarded_chapter6_execution."""

    root: Path
    task_id: int
    operation: str | None
    consumer: str
    gate_result: dict[str, Any]
    input_set_snapshot: dict[str, Any] | None
    scope_ids: tuple[str, ...]
    inherited_lease: bool = False
    lease_receipt_path: str | None = None
    out_dir: Path | None = None
    uses_global_writer_lock: bool = False
    _events: list[dict[str, Any]] = field(default_factory=list)

    @property
    def route(self) -> str:
        return str(self.gate_result.get("route") or "blocked")

    @property
    def input_set_digest(self) -> str | None:
        return self.gate_result.get("input_set_digest")

    @property
    def legacy_a_passthrough(self) -> bool:
        return bool(self.gate_result.get("legacy_a_passthrough"))

    def revalidate_boundary(
        self,
        step_name: str = "",
        *,
        model_invocation: bool = False,
        file_write: bool = False,
    ) -> dict[str, Any]:
        """Re-verify the gate & InputSet before model calls, file writes, or test steps."""
        started = time.monotonic()
        expected_digest = self.input_set_digest
        res, _live_iset = _evaluate_gate_core(
            self.root,
            self.task_id,
            operation=self.operation,
            expected_input_set_digest=expected_digest,
            expected_input_set_snapshot=self.input_set_snapshot,
            consumer=self.consumer,
            lock_mode="scope" if not self.legacy_a_passthrough else "none",
            check_legacy_a_obligations=True,
            started=started,
        )
        if not res["ok"]:
            record_chapter6_gate_event(
                self.root,
                task_id=self.task_id,
                consumer=self.consumer,
                event_kind="boundary_drift_stopped",
                gate_result=res,
                out_dir=self.out_dir,
                extra={
                    "step_name": step_name,
                    "model_invocation_blocked": bool(model_invocation),
                    "file_write_blocked": bool(file_write),
                },
            )
            raise Chapter6GateBlockedError(res)

        _execution_boundary._verify_execution_boundary_scope(_OWNER, self, res, started, step_name)
        self.gate_result = res
        return res


@contextmanager
def guarded_chapter6_execution(
    root: Path | str,
    task_id: Any,
    *,
    operation: str | None = None,
    consumer: str = "chapter6",
    out_dir: Path | str | None = None,
) -> Iterator[Chapter6ExecutionHandle]:
    """Acquire business-scope lease (or verify parent lease) and enforce unified Chapter 6 gate."""
    yield from _execution_context.guarded_chapter6_execution(_OWNER, root, task_id, operation=operation, consumer=consumer, out_dir=out_dir)


# ---------------------------------------------------------------------------
# Protected State Writers & test_refs Sync Guard
# ---------------------------------------------------------------------------


def validate_taskmaster_status_write_guard(
    root: Path | str, task_id: Any, to_status: str, *, sync_views: bool=False,
    target_views: tuple[str, ...] | list[str]=('back', 'gameplay'),
) -> tuple[Path, int, tuple[str, ...], tuple[str, ...]]:
    """Validate status enum, view subset, B-route presence/origin, and pending markers before writing."""
    return _status_write_admission.validate_taskmaster_status_write_guard(_OWNER, root, task_id, to_status, sync_views=sync_views, target_views=target_views)


def write_taskmaster_status_guarded(
    root: Path | str, task_id: Any, to_status: str, *, sync_views: bool=False,
    target_views: tuple[str, ...] | list[str]=('back', 'gameplay'),
) -> dict[str, Any]:
    """Update Task status under a short scope_guard, keeping tasks.json sole authority and projection invariant."""
    return _status_write_entry.write_taskmaster_status_guarded(_OWNER, root, task_id, to_status, sync_views=sync_views, target_views=target_views)


def guard_task_test_refs_sync(root: Path | str, task_id: Any, *, changed: bool) -> dict[str, Any]:
    """Guard test_refs sync helpers: zero write if unchanged; block B-route and frozen-A mutation."""
    return _guard_test_refs.guard_task_test_refs_sync(_OWNER, root, task_id, changed=changed)


# ---------------------------------------------------------------------------
# Observability Events & Report Writer
# ---------------------------------------------------------------------------


def record_chapter6_gate_event(
    root: Path | str, *, task_id: int | str | None, consumer: str, event_kind: str,
    gate_result: dict[str, Any] | None=None, out_dir: Path | str | None=None,
    extra: dict[str, Any] | None=None,
) -> str:
    """Append one deterministic JSONL event under logs/ci/.../chapter6-gate-events.jsonl."""
    return _event_reports.record_chapter6_gate_event(_OWNER, root, task_id=task_id, consumer=consumer, event_kind=event_kind, gate_result=gate_result, out_dir=out_dir, extra=extra)


def write_report(root: Path | str, report_path: str | Path, payload: dict[str, Any]) -> str:
    """Write a read-only gate report strictly under logs/ci/ with reparse protection."""
    return _event_reports.write_report(_OWNER, root, report_path, payload)


# ---------------------------------------------------------------------------
# Lightweight Helper for Code Map Internal Scripts & Public CLI Consumers
# ---------------------------------------------------------------------------


def _frozen_a_execution_reason(a_exec_allowed: bool) -> str:
    return "frozen_a_ready" if a_exec_allowed else "frozen_a_readonly"


def enforce_internal_script_gate(root: Path | str, task_id: Any, *, consumer: str, operation: str | None=None) -> dict[str, Any]:
    """Enforce the unified Chapter 6 gate on internal scripts and CLI subcommands.

    - Always validates strict ASCII positive integer task_id.
    - When the repo has any B-route trace, B readiness/reconciliation marker,
      pending apply marker/journal, non-authoritative N/A label, lease env var,
      or ADR-0040, runs the full unified gate (including parent lease
      verification when ENV_LEASE_* is set).
    - On synthetic legacy-only unit-test temp repos with zero B traces and no
      ADR-0040, returns a clean legacy passthrough without writing any files.
    """
    return _internal_gate.enforce_internal_script_gate(_OWNER, root, task_id, consumer=consumer, operation=operation)


def format_gate_block_message(consumer: str, gate_result: dict[str, Any]) -> str:
    """Format a uniform machine-parseable block message for CLI and internal scripts."""
    return _internal_gate.format_gate_block_message(_OWNER, consumer, gate_result)


def _resolve_gate_task_origin(root_path, tid, *, operation):
    return task_resolver.resolve_task_origin(root_path, tid, operation=operation)
