"""Live B-route revalidation, read-only recovery guard, drift stop, and anti-whitewash checks.

Responsibilities:
- Revalidate live Story 3.8 unified gate (InputSet, Chapter 5 readiness, Stage-5 obligations)
  and live Task/dependency eligibility before every recommendation, route, resume, or fork.
- Guarantee strictly zero writes on recommendation-only evaluation.
- Detect pending/damaged markers and journals (capability-apply.pending.json, legacy apply
  journals, unfinished B-route operation journals) and preserve user post-edits on pre-image
  / post-image mismatch without overwriting or auto-applying.
- Allow status-only advances in tasks.json and unrelated scope/HEAD/catalog changes without
  rewriting historical journal after-snapshots or rejecting non-done target Tasks.
- Freeze and compare per-run InputSet snapshots across resume/fork boundaries under public
  lock order (short metadata -> sorted union of business scope_ids; never writer:planning).
- Enforce durable failure budgets, rerun_guard/stop-loss signals across all date directories
  (even when active-task or latest.json is deleted or a new run_id is started or Knowledge
  is rebuilt), and honor Story 2.9 epoch/reopen revocations.
- Unconditionally maintain runtime_verified=False and default_b_enabled=False.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
from typing import Any, Iterator
import uuid

import _b_route_chapter5_readiness as ch5_b
import _b_route_chapter6_gate as ch6_gate
import _b_route_codec as codec
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _planning_apply_journal as journal
import _b_route_operation_scope as op_scope
import _b_route_preflight as preflight
import _b_route_task_resolver as task_resolver
import _mvg_capability_recovery as mvg_recovery
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_chapter6_recovery_diagnostics as _diagnostics
import _b_route_chapter6_recovery_local_observations as _local_observations
import _b_route_chapter6_recovery_journal_targets as _journal_targets
import _b_route_chapter6_recovery_journal_overlap as _journal_overlap
import _b_route_chapter6_recovery_pending_journal_scan as _pending_journal_scan
import _b_route_chapter6_recovery_eligibility as _eligibility
import _b_route_chapter6_recovery_revocation_references as _revocation_references
import _b_route_chapter6_recovery_epoch_and_reopen as _epoch_and_reopen
import _b_route_chapter6_recovery_product_fingerprint as _product_fingerprint
import _b_route_chapter6_recovery_recovery_baseline as _recovery_baseline
import _b_route_chapter6_recovery_durable_recovery as _durable_recovery
import _b_route_chapter6_recovery_blocked_recovery as _blocked_recovery
import _b_route_chapter6_recovery_candidate_recovery_scope as _candidate_recovery_scope
import _b_route_chapter6_recovery_recovery_entry as _recovery_entry
import _b_route_chapter6_recovery_recovery_report as _recovery_report
import _b_route_chapter6_recovery_recovery_scope as _recovery_scope
import _b_route_chapter6_recovery_recovery_boundary as _recovery_boundary

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

from _b_route_chapter6_recovery_recovery_constants import (
    SCHEMA, RECOVERY_INPUT_SET_SCHEMA, RECOVERY_INPUT_SET_FILENAME, REOPEN_DIR, INVARIANT_FLAGS,
    _STOP_LOSS_DIAG_KEYS, _PRODUCT_ROOT_DIRS, _PRODUCT_FILE_EXTENSIONS, _NON_PRODUCT_PREFIXES,
    _EXCLUDED_DIR_PARTS, _READONLY_ROUTE_CONSUMERS, _NEEDS_FIX_BLOCKING_STOP_LOSS,
    _INELIGIBLE_TASK_STATUSES,
)


class Chapter6RecoveryBlockedError(ch6_gate.Chapter6GateBlockedError):
    """Raised when Chapter 6 recovery validation or boundary revalidation blocks execution."""

    def __init__(self, recovery_result: dict[str, Any]):
        self.recovery_result = deepcopy(recovery_result)
        super().__init__(recovery_result)


def _diag(
    code: codec.ReasonCode, *, stage: codec.Stage=codec.Stage.BUNDLE, entity_id: str | None=None,
    expected: Any=None, actual: Any=None, resume_ref: str | None=None,
) -> dict[str, Any]:
    return _diagnostics._diag(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)
_safe_read_json = _bind_child(_diagnostics._safe_read_json, _OWNER)
_safe_read_jsonl = _bind_child(_local_observations._safe_read_jsonl, _OWNER)
_repo_rel = _bind_child(_local_observations._repo_rel, _OWNER)
_extract_resume_ref = _bind_child(_local_observations._extract_resume_ref, _OWNER)
_file_raw_digest = _bind_child(_local_observations._file_raw_digest, _OWNER)
_normalize_digest_hex = _bind_child(_local_observations._normalize_digest_hex, _OWNER)
_check_journal_target_post_edits = _bind_child(_journal_targets._check_journal_target_post_edits, _OWNER)

_INCOMPLETE_EXTERNAL_STATES = frozenset(
    {
        "pending",
        "in_progress",
        "in-progress",
        "prepared",
        "reserved",
        "applying",
        "applied",
        "verifying",
        "verified",
        "publishing",
        "interrupted",
        "partial",
    }
)
_extract_doc_task_ids = _bind_child(_journal_overlap._extract_doc_task_ids, _OWNER)
_operation_overlaps_scope = _bind_child(_journal_overlap._operation_overlaps_scope, _OWNER)

def _inspect_pending_and_post_edits(root_path: Path, tid: int, *, scope_ids: list[str] | tuple[str, ...] | set[str] | None=None) -> dict[str, Any]:
    """Read-only inspection of pending markers, legacy apply journals, and B-route operations."""
    return _pending_journal_scan._inspect_pending_and_post_edits(_OWNER, root_path, tid, scope_ids=scope_ids)
_effective_dependencies_for_task = _bind_child(_eligibility._effective_dependencies_for_task, _OWNER)

def _check_task_and_dependency_eligibility(root_path: Path, tid: int, *, gate_res: dict[str, Any] | None=None) -> dict[str, Any]:
    """Recompute live Task and multi-hop transitive dependency eligibility from tasks.json without requiring self done."""
    return _eligibility._check_task_and_dependency_eligibility(_OWNER, root_path, tid, gate_res=gate_res)
_extract_binding_revisions = _bind_child(_revocation_references._extract_binding_revisions, _OWNER)
_read_mvg_recovery_registry_readonly = _bind_child(_revocation_references._read_mvg_recovery_registry_readonly, _OWNER)
_extract_proof_paths = _bind_child(_revocation_references._extract_proof_paths, _OWNER)
_is_doc_revoked_or_reopened = _bind_child(_revocation_references._is_doc_revoked_or_reopened, _OWNER)
_check_proof_ref_revocation = _bind_child(_revocation_references._check_proof_ref_revocation, _OWNER)

def _check_epoch_and_reopen_revocations(
    root_path: Path, tid: int, *, gate_res: dict[str, Any] | None=None,
    run_baseline: dict[str, Any] | None=None, durable_signals: dict[str, Any] | None=None,
) -> dict[str, Any]:
    """Honor Story 2.9 epoch clears and reopen revocations independently of marker deletion or run_dir."""
    return _epoch_and_reopen._check_epoch_and_reopen_revocations(_OWNER, root_path, tid, gate_res=gate_res, run_baseline=run_baseline, durable_signals=durable_signals)
_product_tree_fingerprint = _bind_child(_product_fingerprint._product_tree_fingerprint, _OWNER)

def load_run_recovery_baseline(root_path: Path, run_dir: Path | None) -> dict[str, Any] | None:
    """Load frozen recovery-input-set.json strictly (fail-closed on corrupt file) or gate event fallback."""
    return _recovery_baseline.load_run_recovery_baseline(_OWNER, root_path, run_dir)
_compare_run_baseline_to_live = _bind_child(_recovery_baseline._compare_run_baseline_to_live, _OWNER)

def scan_durable_recovery_signals(root: Path | str, task_id: Any, *, current_run_dir: Path | str | None=None) -> dict[str, Any]:
    """Scan all durable task run directories across all date folders; immune to deleted markers or rebuilt Knowledge."""
    return _durable_recovery.scan_durable_recovery_signals(_OWNER, root, task_id, current_run_dir=current_run_dir)


def _blocked_recovery_result(
    *, task_id: int | None, operation: str | None, consumer: str, recommendation_only: bool,
    route: str, reason_code: str, reason: str, return_stage: str | None, resume_ref: str | None,
    diagnostics: list[dict[str, Any]], started: float,
    durable_signals: dict[str, Any] | None=None, route_required: str | None=None,
    extra: dict[str, Any] | None=None,
) -> dict[str, Any]:
    return _blocked_recovery._blocked_recovery_result(_OWNER, task_id=task_id, operation=operation, consumer=consumer, recommendation_only=recommendation_only, route=route, reason_code=reason_code, reason=reason, return_stage=return_stage, resume_ref=resume_ref, diagnostics=diagnostics, started=started, durable_signals=durable_signals, route_required=route_required, extra=extra)
_resolve_candidate_task_scopes = _bind_child(_candidate_recovery_scope._resolve_candidate_task_scopes, _OWNER)

def evaluate_chapter6_recovery(
    root: Path | str, task_id: Any, *, run_dir: Path | str | None=None, operation: str='resume',
    recommendation_only: bool=True, consumer: str='resume_task', lock_mode: str='none',
    enforce_durable_stop_loss: bool=True, current_run_dir: Path | str | None=None,
) -> dict[str, Any]:
    """Read-only zero-write live recovery revalidator across gate, pending, eligibility, baseline, reopen, and stop-loss."""
    return _recovery_entry.evaluate_chapter6_recovery(_OWNER, root, task_id, run_dir=run_dir, operation=operation, recommendation_only=recommendation_only, consumer=consumer, lock_mode=lock_mode, enforce_durable_stop_loss=enforce_durable_stop_loss, current_run_dir=current_run_dir)


def write_recovery_input_set(
    root: Path | str, out_dir: Path | str, recovery_result: dict[str, Any], *,
    input_set_snapshot: dict[str, Any] | None=None,
) -> Path:
    """Persist frozen recovery-input-set.json in out_dir during explicit recovery execution (never in recommendation-only)."""
    return _recovery_report.write_recovery_input_set(_OWNER, root, out_dir, recovery_result, input_set_snapshot=input_set_snapshot)


def format_recovery_block_message(consumer: str, res: dict[str, Any]) -> str:
    return _recovery_report.format_recovery_block_message(_OWNER, consumer, res)


@dataclass
class Chapter6RecoveryHandle:
    """Active handle yielded by guarded_chapter6_recovery."""

    root: Path
    task_id: int
    operation: str
    consumer: str
    recovery_result: dict[str, Any]
    input_set_snapshot: dict[str, Any] | None
    scope_ids: tuple[str, ...]
    inherited_lease: bool = False
    lease_receipt_path: str | None = None
    out_dir: Path | None = None
    frozen_baseline_path: Path | None = None
    uses_global_writer_lock: bool = False

    @property
    def legacy_a_passthrough(self) -> bool:
        return bool(self.recovery_result.get("legacy_a_passthrough"))

    @property
    def input_set_digest(self) -> str | None:
        return self.recovery_result.get("input_set_digest")

    def revalidate_boundary(
        self,
        step_name: str = "",
        *,
        model_invocation: bool = False,
        file_write: bool = False,
    ) -> dict[str, Any]:
        """Re-check gate, frozen InputSet, pending/post-edits, eligibility, and reopen before model calls or writes."""
        if self.legacy_a_passthrough:
            return self.recovery_result
        res = evaluate_chapter6_recovery(
            self.root,
            self.task_id,
            run_dir=self.out_dir,
            operation=self.operation,
            recommendation_only=False,
            consumer=self.consumer,
            lock_mode="none",
            enforce_durable_stop_loss=False,
        )
        if not res.get("ok"):
            if self.out_dir is not None:
                ch6_gate.record_chapter6_gate_event(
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
            raise Chapter6RecoveryBlockedError(res)
        _recovery_boundary._verify_recovery_boundary_input_set(_OWNER, self, res)
        live_scopes = tuple(sorted(str(s) for s in list(res.get("scope_ids") or []) if s))
        if not set(live_scopes).issubset(set(self.scope_ids)):
            diag = _diag(
                codec.ReasonCode.INPUT_STALE,
                stage=codec.Stage.BUNDLE,
                entity_id=str(self.task_id),
                expected=list(self.scope_ids),
                actual={"scope_ids": list(live_scopes), "return_stage": "3C"},
            )
            blocked = _blocked_recovery_result(
                task_id=self.task_id,
                operation=self.operation,
                consumer=self.consumer,
                recommendation_only=False,
                route=str(res.get("route") or "B"),
                reason_code=codec.ReasonCode.INPUT_STALE.value,
                reason="mid_recovery_scope_expanded",
                return_stage="3C",
                resume_ref=None,
                diagnostics=[diag],
                started=time.monotonic(),
            )
            raise Chapter6RecoveryBlockedError(blocked)
        self.recovery_result = res
        return res


@contextmanager
def guarded_chapter6_recovery(
    root: Path | str,
    task_id: Any,
    *,
    run_dir: Path | str | None = None,
    out_dir: Path | str | None = None,
    operation: str = "resume",
    consumer: str = "recovery",
    enforce_durable_stop_loss: bool = True,
) -> Iterator[Chapter6RecoveryHandle]:
    """Acquire business-scope locks in public lock order (short metadata -> sorted union scopes) and freeze recovery InputSet."""
    yield from _recovery_scope.guarded_chapter6_recovery(_OWNER, root, task_id, run_dir=run_dir, out_dir=out_dir, operation=operation, consumer=consumer, enforce_durable_stop_loss=enforce_durable_stop_loss)
