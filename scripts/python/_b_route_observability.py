"""Read-only B-route process observability & unified diagnostics aggregation (Story 4.8).

Aggregates stage events, timing/budget measurements, unified six-field Diagnostics,
three disjoint reuse classes, stop-loss / no-progress retry / rework signals, and
non-offsettable quality-floor checks from bounded repository ``logs/**`` artifacts.

Invariants:
- Strictly read-only (never mutates authority files, Taskmaster, catalog, pointers,
  timestamps, or Knowledge snapshots; never creates an analytics database or a
  second state machine; never triggers an implicit global Knowledge refresh).
- Bounded inspection only: NEVER calls ``rglob`` over ``logs/ci/mvg-planning`` or
  ``logs/ci/capability-planning``.
- Reuses ONLY existing ``_b_route_codec.ReasonCode`` and ``_b_route_codec.Stage``
  members without extending enums or modifying the 7 FORMAL schemas.
- Separates observed active elapsed time, paused wall-clock spans, reserved request
  budgets, verified actual dispatches, model estimates, and ``"unknown"`` billed cost.
- Enforces zero speedup, cost-reduction, two-hour wall-clock, fixed task-count, or
  man-hour gates.
- Process metrics can NEVER offset any of the 5 quality-floor regressions.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import _b_route_codec as codec
import _b_route_inventory as inventory
import _b_route_knowledge_projection as projection
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_observability_io_guards as _io_guards
import _b_route_observability_value_normalization as _value_normalization
import _b_route_observability_diagnostics as _diagnostics
import _b_route_observability_event_identity as _event_identity
import _b_route_observability_read_files as _read_files
import _b_route_observability_jsonl_rows as _jsonl_rows
import _b_route_observability_event_timing as _event_timing
import _b_route_observability_source_scan as _source_scan
import _b_route_observability_planning_run_scan as _planning_run_scan
import _b_route_observability_journal_observation as _journal_observation
import _b_route_observability_operation_scan as _operation_scan
import _b_route_observability_chapter6_scan as _chapter6_scan
import _b_route_observability_coverage_reuse as _coverage_reuse
import _b_route_observability_evidence_scan as _evidence_scan
import _b_route_observability_baseline_comparison as _baseline_comparison
import _b_route_observability_report_builder as _report_builder
import _b_route_observability_aggregate_state as _aggregate_state
import _b_route_observability_aggregate_diagnostics as _aggregate_diagnostics
import _b_route_observability_aggregate_quality as _aggregate_quality
import _b_route_observability_aggregate_event as _aggregate_event

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
from _b_route_evidence_reuse import _VOLATILE_EVENT_FIELDS

from _b_route_observability_constants import (
    SCHEMA_VERSION, BASELINE_SCHEMA_VERSIONS, MAX_LOG_DATES, MAX_BOUNDED_RUNS, MAX_PLANNER_RUN_DIRS,
    MAX_OPERATION_DIRS, MAX_FILES_PER_DIR, MAX_JSONL_LINES, RESERVED_PRODUCER_PREFIXES,
    _DATED_RESERVED_EXACT, _DATED_RESERVED_PREFIXES, DIAGNOSTIC_CATEGORIES, QUALITY_FLOOR_KINDS,
    GOVERNANCE_THRESHOLDS, INVARIANTS, _REASON_VALUES, _STAGE_VALUES, _DIAG_SIX_KEYS,
    _REASON_TO_CATEGORY,
)
from _b_route_observability_schemas import (
    _KNOWN_SCHEMA_VERSIONS,
)

from _b_route_observability_paths import (
    _EXECUTION_FAULT_KEYWORDS, _ID_FILTER_RE, _FS_SEGMENT_RE, _DATE_DIR_RE, _DISPATCH_FILE_RE,
    _CROSS_CLASS_PLANNING_SOURCES,
)

# ---------------------------------------------------------------------------
# Strict Validation, Path Safety & Diagnostics Helpers
# ---------------------------------------------------------------------------


def _error(code: codec.ReasonCode, stage: codec.Stage, entity: Any, expected: Any, actual: Any,
           resume_ref: str | None = None) -> codec.CodecError:
    return codec.CodecError(codec.Diagnostic(
        code, stage, None if entity is None else str(entity), expected, actual, resume_ref,
    ))
_is_safe_fs_segment = _bind_child(_io_guards._is_safe_fs_segment, _OWNER)
_validate_root = _bind_child(_io_guards._validate_root, _OWNER)
_check_ancestors_no_reparse = _bind_child(_io_guards._check_ancestors_no_reparse, _OWNER)

def _safe_rel_path(root: Path, value: Any, *, field: str, allow_logs: bool=True) -> tuple[Path, str]:
    """Validate repo-relative path via safe_input + no_reparse BEFORE .resolve()."""
    return _io_guards._safe_rel_path(_OWNER, root, value, field=field, allow_logs=allow_logs)
_is_reserved_producer_log_path = _bind_child(_io_guards._is_reserved_producer_log_path, _OWNER)

def validate_reserved_log_write_path(root: Path | str, rel_path: Any, *, suffix: str, field: str) -> tuple[Path, str, Path]:
    """Validate a canonical non-reserved logs/**/*<suffix> write path with ancestor no_reparse BEFORE .resolve()."""
    return _io_guards.validate_reserved_log_write_path(_OWNER, root, rel_path, suffix=suffix, field=field)
_validate_filter = _bind_child(_value_normalization._validate_filter, _OWNER)
_sha256_bytes = _bind_child(_value_normalization._sha256_bytes, _OWNER)
_parse_iso_seconds = _bind_child(_value_normalization._parse_iso_seconds, _OWNER)
_finite_nonneg_float = _bind_child(_value_normalization._finite_nonneg_float, _OWNER)
_positive_or_zero_int = _bind_child(_value_normalization._positive_or_zero_int, _OWNER)
_first_nonneg_int = _bind_child(_value_normalization._first_nonneg_int, _OWNER)
_first_nonneg_float = _bind_child(_value_normalization._first_nonneg_float, _OWNER)

def _normalize_attempt(value: Any, default: int | str=1) -> int | str:
    return _value_normalization._normalize_attempt(_OWNER, value, default)
_normalize_request_identity = _bind_child(_value_normalization._normalize_request_identity, _OWNER)
_locator = _bind_child(_value_normalization._locator, _OWNER)

def classify_diagnostic_category(
    reason_code: str,
    *,
    explicit_category: str | None=None,
    expected: Any=None,
    actual: Any=None,
    producer_error_type: str | None=None,
) -> str:
    """Derive deterministic diagnostic_category strictly from authoritative ReasonCode/error origin."""
    return _diagnostics.classify_diagnostic_category(_OWNER, reason_code, explicit_category=explicit_category, expected=expected, actual=actual, producer_error_type=producer_error_type)


def normalize_unified_diagnostic(
    value: Any,
    *,
    default_entity: Any=None,
    default_resume_ref: str | None=None,
    original_locator: dict[str, Any] | None=None,
    explicit_category: str | None=None,
    producer_error_type: str | None=None,
) -> dict[str, Any]:
    """Preserve a valid six-field Diagnostic verbatim and derive diagnostic_category strictly from ReasonCode/origin."""
    return _diagnostics.normalize_unified_diagnostic(_OWNER, value, default_entity=default_entity, default_resume_ref=default_resume_ref, original_locator=original_locator, explicit_category=explicit_category, producer_error_type=producer_error_type)


def _make_diag(
    code: codec.ReasonCode,
    stage: codec.Stage | None,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None=None,
    *,
    original_locator: dict[str, Any] | None=None,
    explicit_category: str | None=None,
) -> dict[str, Any]:
    return _diagnostics._make_diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref, original_locator=original_locator, explicit_category=explicit_category)


def canonical_event_id(event_payload: dict[str, Any]) -> str:
    """Compute canonical event_id identically to _b_route_evidence_reuse.append_deduplicated_event."""
    return _event_identity.canonical_event_id(_OWNER, event_payload)
_rel_posix = _bind_child(_event_identity._rel_posix, _OWNER)

# ---------------------------------------------------------------------------
# Aggregation State & Quality Floor Analyzer
# ---------------------------------------------------------------------------

class _Aggregator:
    def __init__(
        self,
        root: Path,
        *,
        operation_id: str | None = None,
        run_id: str | None = None,
        scope_id: str | None = None,
        flow_id: str | None = None,
        stage: str | None = None,
        task_id: str | None = None,
    ) -> None:
        return _aggregate_state._aggregate_init(
            _OWNER, self, root, operation_id, run_id, scope_id, flow_id, stage, task_id,
        )

    def matches_filters(
        self,
        *,
        operation_or_run_id: str | None = None,
        scope_or_flow_id: str | None = None,
        stage: str | None = None,
        task_id: Any = None,
    ) -> bool:
        return _aggregate_state._aggregate_matches_filters(
            _OWNER, self, operation_or_run_id, scope_or_flow_id, stage, task_id,
        )

    def add_diagnostic(self, diag: dict[str, Any]) -> None:
        return _aggregate_state._aggregate_add_diagnostic(
            _OWNER, self, diag,
        )

    def add_data_gap(self, gap: dict[str, Any]) -> None:
        return _aggregate_state._aggregate_add_data_gap(
            _OWNER, self, gap,
        )

    def add_planning_adoption_record(self, rec: dict[str, Any]) -> None:
        """Deduplicate Story 2.9 planning adoption entries by (source_transaction_id, target_run_id, capability_id)."""
        return _aggregate_state._aggregate_add_planning_adoption_record(
            _OWNER, self, rec,
        )

    def add_apply_journal_record(self, rec: dict[str, Any], *, target_path: str, phase: str) -> None:
        """Deduplicate journal entries across .json/.pending.json/operations/<id> by (operation_id, target_path, phase)."""
        return _aggregate_state._aggregate_add_apply_journal_record(
            _OWNER, self, rec, target_path, phase,
        )

    def ingest_payload_diagnostics(self, payload: dict[str, Any], *, rel: str, sha: str | None, entity: Any = None) -> None:
        return _aggregate_diagnostics._aggregate_ingest_payload_diagnostics(
            _OWNER, self, payload, rel, sha, entity,
        )

    def record_regression(
        self,
        kind: str,
        *,
        entity_id: Any,
        reason_code: codec.ReasonCode,
        detail: Any,
        rel: str,
        sha: str | None,
    ) -> None:
        return _aggregate_diagnostics._aggregate_record_regression(
            _OWNER, self, kind, entity_id, reason_code, detail, rel, sha,
        )

    def inspect_quality_floor(self, payload: dict[str, Any], *, rel: str, sha: str | None, entity: Any = None) -> None:
        """Inspect any governance/scope/receipt/verdict/handoff/event payload for the 5 quality-floor regressions."""
        return _aggregate_quality._aggregate_inspect_quality_floor(
            _OWNER, self, payload, rel, sha, entity,
        )

    def add_event(
        self,
        *,
        raw_event: dict[str, Any] | None,
        event_id: str | None = None,
        operation_or_run_id: str | None,
        scope_or_flow_id: str | None,
        stage: str,
        attempt: int | str,
        event_type: str,
        status: str,
        executor: dict[str, Any],
        original_locator: dict[str, Any],
        observed_active_elapsed_seconds: float | str,
        paused_or_wall_clock_seconds: float | str = "unknown",
        actual_dispatch_count: int = 0,
        build_prewarm_summary: dict[str, int] | None = None,
        reuse_refs: list[dict[str, Any]] | None = None,
        return_stage: str | None = None,
        termination_reason: str | None = None,
        task_id: Any = None,
        failed_step: str | None = None,
        reason_code: str | None = None,
        issue_count: int | None = None,
        defect_class: str | None = None,
        include_in_active_elapsed_sum: bool = True,
    ) -> bool:
        return _aggregate_event._aggregate_add_event(
            _OWNER, self, raw_event, event_id, operation_or_run_id, scope_or_flow_id, stage, attempt, event_type, status, executor, original_locator, observed_active_elapsed_seconds, paused_or_wall_clock_seconds, actual_dispatch_count, build_prewarm_summary, reuse_refs, return_stage, termination_reason, task_id, failed_step, reason_code, issue_count, defect_class, include_in_active_elapsed_sum,
        )

    def record_model_estimates(self, payload: dict[str, Any]) -> None:
        return _aggregate_state._aggregate_record_model_estimates(
            _OWNER, self, payload,
        )

    def compute_no_progress_retries(self) -> list[dict[str, Any]]:
        return _aggregate_state._aggregate_compute_no_progress_retries(
            _OWNER, self,
        )

    def compute_duplicate_test_executions(self) -> list[dict[str, Any]]:
        return _aggregate_state._aggregate_compute_duplicate_test_executions(
            _OWNER, self,
        )


# ---------------------------------------------------------------------------
# Bounded Safe Disk Readers
# ---------------------------------------------------------------------------

def _safe_children(
    directory: Path,
    agg: _Aggregator,
    *,
    dirs_only: bool=False,
    files_only: bool=False,
    limit: int=MAX_FILES_PER_DIR,
    sort_by_mtime_desc: bool=False,
) -> list[Path]:
    """Bounded one-level directory listing with ancestor + child reparse-point checks (never rglob)."""
    return _read_files._safe_children(_OWNER, directory, agg, dirs_only=dirs_only, files_only=files_only, limit=limit, sort_by_mtime_desc=sort_by_mtime_desc)


def _read_strict_json(agg: _Aggregator, path: Path, *, validate_schema_version: bool=True) -> tuple[dict[str, Any] | None, str | None, str]:
    """Read and strict-decode a JSON object file; emit deduplicated diagnostics on reparse/corruption/unknown schema."""
    return _read_files._read_strict_json(_OWNER, agg, path, validate_schema_version=validate_schema_version)
_read_strict_jsonl = _bind_child(_jsonl_rows._read_strict_jsonl, _OWNER)

# ---------------------------------------------------------------------------
# Per-Source Bounded Scanners
# ---------------------------------------------------------------------------

_wall_clock_from_payload = _bind_child(_event_timing._wall_clock_from_payload, _OWNER)
_active_elapsed_from_payload = _bind_child(_event_timing._active_elapsed_from_payload, _OWNER)
_scan_3a_sources = _bind_child(_source_scan._scan_3a_sources, _OWNER)
_is_receipt_dispatched = _bind_child(_source_scan._is_receipt_dispatched, _OWNER)
_scan_3b_planning_runs = _bind_child(_planning_run_scan._scan_3b_planning_runs, _OWNER)
_extract_journal_targets = _bind_child(_journal_observation._extract_journal_targets, _OWNER)

def _ingest_apply_journal(agg: _Aggregator, path: Path, *, default_op_id: str | None=None) -> None:
    """Inspect a journal/operation record read-only and classify Class 2 apply_idempotent_noop."""
    return _journal_observation._ingest_apply_journal(_OWNER, agg, path, default_op_id=default_op_id)
_scan_governed_operations = _bind_child(_operation_scan._scan_governed_operations, _OWNER)
_scan_chapter6_and_runtime = _bind_child(_chapter6_scan._scan_chapter6_and_runtime, _OWNER)
_is_cross_class_runtime_claim = _bind_child(_coverage_reuse._is_cross_class_runtime_claim, _OWNER)
_ingest_coverage_receipt = _bind_child(_coverage_reuse._ingest_coverage_receipt, _OWNER)
_scan_mvg_acceptance = _bind_child(_evidence_scan._scan_mvg_acceptance, _OWNER)

def _ingest_events_jsonl(
    agg: _Aggregator,
    path: Path,
    *,
    default_stage: str='unknown',
    default_run_id: str | None=None,
    default_task_id: str | None=None,
) -> None:
    return _evidence_scan._ingest_events_jsonl(_OWNER, agg, path, default_stage=default_stage, default_run_id=default_run_id, default_task_id=default_task_id)
_ingest_verdict_or_scope_ref = _bind_child(_evidence_scan._ingest_verdict_or_scope_ref, _OWNER)

# ---------------------------------------------------------------------------
# Baseline Comparison (AC-2)
# ---------------------------------------------------------------------------

_evaluate_baseline = _bind_child(_baseline_comparison._evaluate_baseline, _OWNER)

# ---------------------------------------------------------------------------
# Public Entrypoints
# ---------------------------------------------------------------------------

def build_b_route_observability_report(
    root: Path | str,
    *,
    operation_id: str | None=None,
    run_id: str | None=None,
    scope_id: str | None=None,
    flow_id: str | None=None,
    stage: str | None=None,
    task_id: str | None=None,
    events_logs: list[str] | None=None,
    baseline_ref: str | None=None,
    verdict_or_scope_refs: list[str] | None=None,
) -> dict[str, Any]:
    """Build a read-only 5-axis process observability & unified diagnostics report."""
    return _report_builder.build_b_route_observability_report(_OWNER, root, operation_id=operation_id, run_id=run_id, scope_id=scope_id, flow_id=flow_id, stage=stage, task_id=task_id, events_logs=events_logs, baseline_ref=baseline_ref, verdict_or_scope_refs=verdict_or_scope_refs)


def write_observability_report(root: Path, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write an optional observability report strictly under non-reserved logs/**/*.json."""
    target, _cleaned, root_path = validate_reserved_log_write_path(
        root, report_rel, suffix=".json", field="report",
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _check_ancestors_no_reparse(root_path, target)
        tmp = target.with_name(target.name + ".tmp")
        inventory.no_reparse(tmp)
    except ValueError as exc:
        raise _error(codec.ReasonCode.UNSAFE_PATH, codec.Stage.PATH, "report",
                     "report parent and .tmp sibling without symlink or reparse point",
                     str(exc)[:200], report_rel) from exc
    data = json.dumps(payload, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(data)
    os.replace(tmp, target)
    return target
