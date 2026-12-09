"""Unified B-route InputSet builder, freshness evaluator, and business-scope guard.

This module is the single owner of:
- Constructing the complete, normalized Task InputSet across Story 3.3 applicable
  plans, Story 3.4 bindings (including optional single-slot candidate binding
  replacement), Task definition projections, ADRs/Overlays/Contracts, MVG manifests
  or legal non-Flow other_verification evidence, transitive dependency closures,
  and policy/codec/environment rules.
- Computing the deterministic ``input_set_digest`` without hashing volatile
  whole-file containers (catalog.revision, origins.revision, Task status, unrelated
  Tasks, or Git HEAD).
- Comparing against a baseline InputSet to emit exact ``invalidated_items`` and
  the earliest owning ``return_stage`` (3A | 3B | 3C | 4 | 5).
- Providing ``guarded_input_set`` which holds only business scope leases
  (``review_only=True``, never acquiring the global writer lock) and revalidates
  both upon entering the lease and on explicit ``revalidate()``.

Default read-only mode creates zero directories, files, or locks. Never grants
``execution_authorized``, ``readiness``, ``runtime_verified``, or
``default_b_enabled``.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from collections import deque
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Any, Callable, Iterator

import _b_route_adoption_review as adoption_review
import _b_route_chapter4_binding as ch4_binding
import _b_route_codec as codec
import _b_route_commit as commit
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_preflight as preflight
import _b_route_protection as protection
import _b_route_record_owners as record_owners
import _b_route_records as records
import _b_route_task_resolver as resolver
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_input_set_stage5_tags as _stage5_tags
import _b_route_input_set_diagnostics as _diagnostics
import _b_route_input_set_result_state as _result_state
import _b_route_input_set_item_records as _item_records
import _b_route_input_set_baseline_validation as _baseline_validation
import _b_route_input_set_item_comparison as _item_comparison
import _b_route_input_set_receipt_seals as _receipt_seals
import _b_route_input_set_owned_ref_validation as _owned_ref_validation
import _b_route_input_set_owned_ref_observation as _owned_ref_observation
import _b_route_input_set_manifest_inputs as _manifest_inputs
import _b_route_input_set_task_dependencies as _task_dependencies
import _b_route_input_set_task_refs as _task_refs
import _b_route_input_set_candidate_binding_read as _candidate_binding_read
import _b_route_input_set_closure_resolution as _closure_resolution
import _b_route_input_set_environment_observation as _environment_observation
import _b_route_input_set_resolve_input as _resolve_input
import _b_route_input_set_read_retry as _read_retry
import _b_route_input_set_guarded_input as _guarded_input

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _chapter5_contract_bindings as contract_bindings
import _mvg_manifest as mvg_manifest
import _planning_apply_journal as journal
import validate_overlay_execution as overlay_exec

from _b_route_input_set_constants import (
    SCHEMA, STAGE_ORDER, STAGE_RANK, LOCK_MODES, DEFAULT_MAX_ATTEMPTS, MAX_ATTEMPTS_LIMIT,
    AUTHORIZATION_FLAGS, _ADR_ID_RE, _DIGEST_RE, _POS_INT_STR_RE, _STAGE5_OBL_PREFIX,
)
_parse_stage5_obl_tag = _bind_child(_stage5_tags._parse_stage5_obl_tag, _OWNER)
_parse_stage5_non_catalog_flows = _bind_child(_stage5_tags._parse_stage5_non_catalog_flows, _OWNER)
_parse_stage5_flow_aliases = _bind_child(_stage5_tags._parse_stage5_flow_aliases, _OWNER)

_ITEM_REQUIRED_KEYS = frozenset(
    {
        "category",
        "locator",
        "raw_digest",
        "normalization_mode",
        "codec_version",
        "normalized_digest",
        "return_stage",
        "sealed_log",
        "committed",
        "details",
    }
)


def _diag(
    code: codec.ReasonCode,
    *,
    stage: codec.Stage=codec.Stage.BUNDLE,
    entity_id: str | None=None,
    expected: Any=None,
    actual: Any=None,
    resume_ref: str | None=None,
) -> dict[str, Any]:
    return _diagnostics._diag(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)


def _fail(
    code: codec.ReasonCode,
    *,
    stage: codec.Stage=codec.Stage.BUNDLE,
    entity_id: str | None=None,
    expected: Any=None,
    actual: Any=None,
    resume_ref: str | None=None,
) -> None:
    return _diagnostics._fail(_OWNER, code, stage=stage, entity_id=entity_id, expected=expected, actual=actual, resume_ref=resume_ref)
_earliest_stage = _bind_child(_diagnostics._earliest_stage, _OWNER)
_stage_for_path = _bind_child(_diagnostics._stage_for_path, _OWNER)
_stage_for_diag = _bind_child(_diagnostics._stage_for_diag, _OWNER)

def _base_result(task_id: int | None, operation: str | None, *, lock_mode: str='none') -> dict[str, Any]:
    return _result_state._base_result(_OWNER, task_id, operation, lock_mode=lock_mode)
_validate_max_attempts = _bind_child(_result_state._validate_max_attempts, _OWNER)
_validate_lock_mode = _bind_child(_result_state._validate_lock_mode, _OWNER)
_json_raw_bytes = _bind_child(_result_state._json_raw_bytes, _OWNER)

def _make_item(
    *,
    category: str,
    locator: str,
    raw_digest: str,
    normalization_mode: str,
    codec_version: str,
    normalized_digest: str,
    return_stage: str,
    sealed_log: bool=False,
    committed: bool=True,
    details: dict[str, Any] | None=None,
) -> dict[str, Any]:
    return _item_records._make_item(_OWNER, category=category, locator=locator, raw_digest=raw_digest, normalization_mode=normalization_mode, codec_version=codec_version, normalized_digest=normalized_digest, return_stage=return_stage, sealed_log=sealed_log, committed=committed, details=details)


def compute_input_set_digest(
    *,
    task_id: int,
    route: str,
    uses_candidate_binding: bool,
    items: list[dict[str, Any]],
) -> str:
    """Compute the canonical InputSet digest strictly from normalized item identities."""
    sorted_items = sorted(items, key=lambda r: (r["category"], r["locator"]))
    canonical_entries = [
        {
            "category": row["category"],
            "locator": row["locator"],
            "normalization_mode": row["normalization_mode"],
            "codec_version": row["codec_version"],
            "normalized_digest": row["normalized_digest"],
            "committed": row["committed"],
        }
        for row in sorted_items
    ]
    return codec.canonical_digest(
        {
            "schema_version": SCHEMA,
            "task_id": task_id,
            "route": route,
            "uses_candidate_binding": bool(uses_candidate_binding),
            "items": canonical_entries,
        }
    )
_validate_baseline_doc = _bind_child(_baseline_validation._validate_baseline_doc, _OWNER)

def compare_input_sets(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Compare two validated InputSet payloads and compute invalidated_items + return_stage."""
    return _item_comparison.compare_input_sets(_OWNER, baseline, current)
_build_receipt_seal_index = _bind_child(_receipt_seals._build_receipt_seal_index, _OWNER)
_validate_owned_ref_syntax = _bind_child(_owned_ref_validation._validate_owned_ref_syntax, _OWNER)

def _observe_owned_ref_items(
    ref: dict[str, Any],
    *,
    observations: preflight.Observations,
    sealed_digests: dict[str, set[str]],
    allow_sealed_logs: bool,
    category: str,
    return_stage: str,
    committed: bool,
    items: dict[tuple[str, str], dict[str, Any]],
    sealed_log_paths: set[str],
    entity_id: str,
    candidate_overlay: dict[str, bytes] | None=None,
) -> list[tuple[str, bytes | None, str]]:
    """Verify an OwnedRef (live non-log bytes + receipt-sealed clean-clone logs) and emit InputSet items."""
    return _owned_ref_observation._observe_owned_ref_items(_OWNER, ref, observations=observations, sealed_digests=sealed_digests, allow_sealed_logs=allow_sealed_logs, category=category, return_stage=return_stage, committed=committed, items=items, sealed_log_paths=sealed_log_paths, entity_id=entity_id, candidate_overlay=candidate_overlay)


def _validate_mvg_manifest_decoupled(
    *,
    root: Path,
    manifest_rel: str,
    manifest_raw: bytes,
    observations: preflight.Observations,
    master_tasks: dict[int, dict[str, Any]],
    entity_id: str,
    candidate_overlay: dict[str, bytes] | None=None,
) -> tuple[dict[str, Any], str]:
    """Validate MVG manifest structure, flows, tests, files, and Task existence decoupled from live Task status."""
    return _manifest_inputs._validate_mvg_manifest_decoupled(_OWNER, root=root, manifest_rel=manifest_rel, manifest_raw=manifest_raw, observations=observations, master_tasks=master_tasks, entity_id=entity_id, candidate_overlay=candidate_overlay)
_parse_dependency_id = _bind_child(_task_dependencies._parse_dependency_id, _OWNER)
_collect_direct_dependencies = _bind_child(_task_dependencies._collect_direct_dependencies, _OWNER)
_compute_dependency_closure = _bind_child(_task_dependencies._compute_dependency_closure, _OWNER)
_task_projection_bundle = _bind_child(_task_dependencies._task_projection_bundle, _OWNER)
_collect_task_adrs_overlays_contracts = _bind_child(_task_refs._collect_task_adrs_overlays_contracts, _OWNER)

def _validate_and_load_candidate_binding(
    *,
    observations: preflight.Observations,
    candidate_binding_path: str,
    task_id: int,
    committed_plan_refs_by_id: dict[str, dict[str, Any]],
    loaded_plans: dict[str, dict[str, Any]],
    catalog: dict[str, Any],
    task_join: records.TaskJoinContext,
    candidate_overlay: dict[str, bytes] | None=None,
) -> tuple[str, bytes, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Strictly validate an explicit uncommitted candidate binding and verify plan_ref + OwnedRefs."""
    return _candidate_binding_read._validate_and_load_candidate_binding(_OWNER, observations=observations, candidate_binding_path=candidate_binding_path, task_id=task_id, committed_plan_refs_by_id=committed_plan_refs_by_id, loaded_plans=loaded_plans, catalog=catalog, task_join=task_join, candidate_overlay=candidate_overlay)
_recompute_task_closure_for_effective_bindings = _bind_child(_closure_resolution._recompute_task_closure_for_effective_bindings, _OWNER)
_collect_environment_items = _bind_child(_environment_observation._collect_environment_items, _OWNER)

def _resolve_once(
    *,
    root_path: Path,
    task_id: int,
    operation: str | None,
    candidate_binding: str | None,
    baseline_arg: dict[str, Any] | str | Path | None,
    lock_mode: str,
    before_reread: Callable[[], None] | None,
    candidate_overlay: dict[str, bytes] | None=None,
) -> tuple[dict[str, Any], bool]:
    """Run one pure read-only InputSet resolution pass. Returns (result, is_drift)."""
    return _resolve_input._resolve_once(_OWNER, root_path=root_path, task_id=task_id, operation=operation, candidate_binding=candidate_binding, baseline_arg=baseline_arg, lock_mode=lock_mode, before_reread=before_reread, candidate_overlay=candidate_overlay)


def resolve_input_set(
    root: Path | str,
    task_id: Any,
    *,
    operation: str | None=None,
    candidate_binding: str | Path | None=None,
    candidate_overlay: dict[str, bytes] | None=None,
    baseline: dict[str, Any] | str | Path | None=None,
    max_attempts: int=DEFAULT_MAX_ATTEMPTS,
    before_reread: Callable[..., None] | None=None,
) -> dict[str, Any]:
    """Pure read-only zero-write InputSet resolver with bounded re-read against transient drift."""
    return _read_retry.resolve_input_set(_OWNER, root, task_id, operation=operation, candidate_binding=candidate_binding, candidate_overlay=candidate_overlay, baseline=baseline, max_attempts=max_attempts, before_reread=before_reread)
_apply_baseline_to_result = _bind_child(_read_retry._apply_baseline_to_result, _OWNER)

@dataclass
class GuardedInputSetHandle:
    """Active handle yielded by ``guarded_input_set`` holding only business scope leases."""

    root: Path
    task_id: int
    operation: str | None
    candidate_binding: str | None
    snapshot: dict[str, Any]
    scope_ids: tuple[str, ...]
    baseline: dict[str, Any] | str | Path | None = None
    lock_mode: str = "scope"
    uses_global_writer_lock: bool = False

    @property
    def input_set_digest(self) -> str:
        return self.snapshot["input_set_digest"]

    def revalidate(self) -> dict[str, Any]:
        """Revalidate under the active business-scope lease; fail closed on pending, drift, or staleness."""
        current = resolve_input_set(
            self.root,
            self.task_id,
            operation=self.operation,
            candidate_binding=self.candidate_binding,
            baseline=None,
            max_attempts=1,
        )
        current["lock_mode"] = self.lock_mode
        current["uses_global_writer_lock"] = False
        if not current["ok"] or not current["stable"]:
            first_diag = current["diagnostics"][0] if current["diagnostics"] else None
            if first_diag is not None:
                raise codec.CodecError(
                    codec.Diagnostic(
                        codec.ReasonCode(first_diag["reason_code"]),
                        codec.Stage(first_diag["stage"]) if first_diag.get("stage") else codec.Stage.BUNDLE,
                        first_diag.get("entity_id"),
                        first_diag.get("expected"),
                        first_diag.get("actual"),
                        first_diag.get("resume_ref"),
                    )
                )
            _fail(
                codec.ReasonCode.INPUT_STALE,
                stage=codec.Stage.BUNDLE,
                entity_id=str(self.task_id),
                expected=self.input_set_digest,
                actual=current.get("input_set_digest"),
            )
        if current["input_set_digest"] != self.input_set_digest:
            cmp_snap = compare_input_sets(self.snapshot, current)
            first_diag = cmp_snap["diagnostics"][0] if cmp_snap["diagnostics"] else None
            if first_diag is not None:
                raise codec.CodecError(
                    codec.Diagnostic(
                        codec.ReasonCode(first_diag["reason_code"]),
                        codec.Stage(first_diag["stage"]) if first_diag.get("stage") else codec.Stage.BUNDLE,
                        first_diag.get("entity_id"),
                        first_diag.get("expected"),
                        first_diag.get("actual"),
                        first_diag.get("resume_ref"),
                    )
                )
            _fail(
                codec.ReasonCode.INPUT_STALE,
                stage=codec.Stage.BUNDLE,
                entity_id=str(self.task_id),
                expected=self.input_set_digest,
                actual=current["input_set_digest"],
            )
        if tuple(current["scope_ids"]) != self.scope_ids:
            _fail(
                codec.ReasonCode.INPUT_STALE,
                stage=codec.Stage.BUNDLE,
                entity_id=str(self.task_id),
                expected=list(self.scope_ids),
                actual=current["scope_ids"],
            )
        if self.baseline is not None:
            _apply_baseline_to_result(self.root, self.task_id, current, self.baseline)
        return current


@contextmanager
def guarded_input_set(
    root: Path | str,
    task_id: Any,
    *,
    operation: str | None = None,
    candidate_binding: str | Path | None = None,
    baseline: dict[str, Any] | str | Path | None = None,
    operation_id: str | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    before_enter_revalidate: Callable[[], None] | None = None,
) -> Iterator[GuardedInputSetHandle]:
    """Acquire ONLY business-scope leases (review_only=True, no global writer lock) and revalidate on entry."""
    yield from _guarded_input.guarded_input_set(_OWNER, root, task_id, operation=operation, candidate_binding=candidate_binding, baseline=baseline, operation_id=operation_id, max_attempts=max_attempts, before_enter_revalidate=before_enter_revalidate)


def write_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Explicit opt-in report writer under logs/ci/; never overwrites existing files."""
    return resolver.write_report(root, report_rel, payload)


def _resolve_input_task_origin(root_path: Path, task_id: int, *, operation: str | None):
    return resolver.resolve_task_origin(root_path, task_id, operation=operation)
