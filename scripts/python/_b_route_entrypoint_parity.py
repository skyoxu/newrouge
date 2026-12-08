"""Unified B-route page execution/recovery trigger, five-entrypoint parity, Windows concurrency checks, and Epic 3->4 handoff.

Responsibilities (Story 3.12):
- AC-1 (PAGE_SHARED_GATE): Shared page trigger service (`handle_page_b_route_trigger`) for
  `POST /api/knowledge/b-route` and pre-flight runtime/MVG gates (`enforce_runtime_task_gate`,
  `enforce_mvg_manifest_gate`) invoked before snapshot preparation or Godot execution.
  Always evaluates live Story 3.8 gate, live Story 3.9 recovery, live Story 3.10 defect
  routing, live `.taskmaster/tasks/tasks.json` Task + multi-hop transitive dependency
  eligibility, and acquires the exact same business-scope lease (`acquire_chapter6_gate_lease`
  / `acquire_runtime_scope_leases`) before any execution side effect. Rejects or ignores
  client-cached readiness/digest/status and snapshot summary authorization, and guarantees
  preview / recommendation_only / workspace triggers never create, mutate, or advance
  `current.json`, `last-known-good.json`, `logs/ci/project-health-knowledge/latest.json`,
  `runtime/latest.json`, or `refs/heads/main`.
- AC-2 (PARITY_APPLICABLE): Five-entrypoint normalized decision and side-effect parity across
  `cli`, `direct`, `resume`, `route`, and `page` for legal Flow B-tasks, legal non-Flow B-tasks
  (`other_verification_refs` without fabricated manifests/APIs), integration-only owner B-tasks,
  and frozen-A / explicit-not-enabled-A tasks.
- AC-3 (TAMPER_BEFORE_FX): Pre-effect rejection parity across all public and direct underlying
  entrypoints on deleted origin/manifest/non-Flow rationale, damaged journals, severed bindings,
  new committed plans joining a shared Task, and unprovable/unknown/blocked origins (never
  falling back to legacy A and covering pre-existing pending tasks).
- AC-4 (WIN_CONCURRENCY): Deterministic Windows state-advancement and recovery verifiers:
  completed-apply status advancement no-op preservation (via real `_b_route_commit.recover` /
  `journal.resume_journal` terminal replay), incomplete-apply raw preimage conflict stop,
  relevant Task projection drift vs irrelevant metadata reuse, and shared-Task multi-plan
  union scope verification plus unresolved-pending blocking even when ephemeral markers are
  deleted.
- AC-5 (EPIC3_HANDOFF): Honest Epic 3 -> Epic 4 handoff summary dynamically verifying real
  consumers, CLI entrypoints, Skills, AGENTS.md, and owning docs while explicitly listing
  unimplemented Epic 4 / Epic 5 capabilities (`flow_completed=False`, `runtime_verified=False`,
  `default_b_enabled=False`).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import ast
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from typing import Any, Callable, Iterator
import uuid

import _b_route_chapter5_readiness as ch5_b
import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_recovery
import _b_route_codec as codec
import _b_route_commit as b_commit
import _b_route_defect_routing as defect_routing
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_operation_scope as op_scope
import _b_route_records as records
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_entrypoint_parity_file_paths as _file_paths
import _b_route_entrypoint_parity_reports as _reports
import _b_route_entrypoint_parity_runtime_scope_lease as _runtime_scope_lease
import _b_route_entrypoint_parity_live_decision as _live_decision
import _b_route_entrypoint_parity_page_run_selection as _page_run_selection
import _b_route_entrypoint_parity_page_decision as _page_decision
import _b_route_entrypoint_parity_page_payloads as _page_payloads
import _b_route_entrypoint_parity_page_route as _page_route
import _b_route_entrypoint_parity_page_trigger as _page_trigger
import _b_route_entrypoint_parity_runtime_task_gate as _runtime_task_gate
import _b_route_entrypoint_parity_manifest_tasks as _manifest_tasks
import _b_route_entrypoint_parity_manifest_gate as _manifest_gate
import _b_route_entrypoint_parity_real_entrypoints as _real_entrypoints
import _b_route_entrypoint_parity_resume_evaluation as _resume_evaluation
import _b_route_entrypoint_parity_route_evaluation as _route_evaluation
import _b_route_entrypoint_parity_evaluate_report as _evaluate_report
import _b_route_entrypoint_parity_journal_lookup as _journal_lookup
import _b_route_entrypoint_parity_completed_replay as _completed_replay
import _b_route_entrypoint_parity_incomplete_replay as _incomplete_replay
import _b_route_entrypoint_parity_win_projection as _win_projection
import _b_route_entrypoint_parity_pending_artifacts as _pending_artifacts
import _b_route_entrypoint_parity_shared_scope_gate as _shared_scope_gate
import _b_route_entrypoint_parity_handoff_report as _handoff_report

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

from _b_route_entrypoint_parity_constants import (
    SCHEMA, PAGE_TRIGGER_SCHEMA, EPIC3_HANDOFF_SCHEMA, RUNTIME_GATE_SCHEMA, WIN_CONCURRENCY_SCHEMA,
    INVARIANT_FLAGS, VALID_PAGE_ACTIONS, VALID_PAGE_MODES, _PAGE_ACTION_TO_OPERATION,
    PUBLICATION_POINTER_PATHS, SPOOFED_CLIENT_CACHE_KEYS, FORBIDDEN_BYPASS_KEYS,
    _INELIGIBLE_TASK_STATUSES, EPIC3_CONSUMERS, _CONSUMER_REQUIRED_SYMBOLS, EPIC3_CLI_COMMANDS,
    EPIC3_OWNING_DOCS, _DOC_REQUIRED_ANCHORS, UNIMPLEMENTED_EPIC4_EPIC5_CAPABILITIES,
    _COMPLETED_JOURNAL_STATES, _INCOMPLETE_JOURNAL_STATES,
)


def _diag(
    code: codec.ReasonCode,
    *,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()
_norm_rel = _bind_child(_file_paths._norm_rel, _OWNER)
_normalize_prefixed_digest = _bind_child(_file_paths._normalize_prefixed_digest, _OWNER)
_safe_read_json = _bind_child(_file_paths._safe_read_json, _OWNER)
_file_sha256_or_none = _bind_child(_file_paths._file_sha256_or_none, _OWNER)
_git_main_ref_or_none = _bind_child(_file_paths._git_main_ref_or_none, _OWNER)
_snapshot_publication_pointers = _bind_child(_file_paths._snapshot_publication_pointers, _OWNER)
_diff_publication_pointers = _bind_child(_file_paths._diff_publication_pointers, _OWNER)

def validate_report_path(root: Path | str, report_rel: str) -> tuple[Path, str]:
    """Validate an explicit canonical new logs/ci/.../*.json report path without touching disk."""
    return _reports.validate_report_path(_OWNER, root, report_rel)


def write_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Exclusively write JSON report under logs/ci/ and stamp report_path BEFORE writing."""
    return _reports.write_report(_OWNER, root, report_rel, payload)


@contextmanager
def acquire_chapter6_gate_lease(
    root: Path | str,
    task_id: Any,
    *,
    operation: str | None = None,
    consumer: str = "page",
    out_dir: Path | str | None = None,
) -> Iterator[ch6_gate.Chapter6ExecutionHandle]:
    """Acquire the exact same Story 3.8 business-scope lease used by CLI and direct entrypoints."""
    with ch6_gate.guarded_chapter6_execution(
        root,
        task_id,
        operation=operation,
        consumer=consumer,
        out_dir=out_dir,
    ) as handle:
        yield handle


@contextmanager
def acquire_runtime_scope_leases(
    root: Path | str,
    gate_res: dict[str, Any],
    *,
    consumer: str = "project_health_runtime",
) -> Iterator[dict[str, Any]]:
    """Acquire business-scope leases for single- or multi-task runtime/MVG runs without self-deadlock."""
    yield from _runtime_scope_lease.acquire_runtime_scope_leases(_OWNER, root, gate_res, consumer=consumer)


def _check_live_transitive_task_eligibility(root_path: Path, tid: int, *, gate_res: dict[str, Any] | None=None) -> dict[str, Any]:
    """Check live .taskmaster/tasks/tasks.json target task + multi-hop transitive dependency eligibility."""
    return _live_decision._check_live_transitive_task_eligibility(_OWNER, root_path, tid, gate_res=gate_res)


def _normalize_public_reason(*, ok: bool, route: str, reason_code: str | None, return_stage: str | None, blocked_by: str | None=None) -> tuple[str, str | None, str | None, bool]:
    """Standardize public rejection mapping across all five entrypoints and underlying modules."""
    return _live_decision._normalize_public_reason(_OWNER, ok=ok, route=route, reason_code=reason_code, return_stage=return_stage, blocked_by=blocked_by)


def _resolve_optional_run_dir(root_path: Path, *, task_id: int, latest: str | None=None, run_id: str | None=None) -> tuple[Path | None, dict[str, Any] | None]:
    """Safely resolve an optional run directory inside root_path without trusting escape or reparse paths."""
    return _page_run_selection._resolve_optional_run_dir(_OWNER, root_path, task_id=task_id, latest=latest, run_id=run_id)


def _evaluate_unified_live_decision(
    root_path: Path,
    tid: int,
    *,
    operation: str | None=None,
    run_dir: Path | None=None,
    consumer: str='page',
    recommendation_only: bool=True,
    enforce_durable_stop_loss: bool=False,
) -> dict[str, Any]:
    """Run live Story 3.9 recovery (which invokes live Story 3.8 gate + pending + eligibility) once."""
    return _page_decision._evaluate_unified_live_decision(_OWNER, root_path, tid, operation=operation, run_dir=run_dir, consumer=consumer, recommendation_only=recommendation_only, enforce_durable_stop_loss=enforce_durable_stop_loss)


def _blocked_page_payload(
    *,
    started: float,
    action: str | None,
    task_id: int | None,
    mode: str,
    preview: bool,
    recommendation_only: bool,
    route: str,
    reason_code: str,
    reason: str,
    return_stage: str | None,
    diagnostics: list[dict[str, Any]],
    blocked_by: str='b_route_chapter6_gate',
    resume_ref: str | None=None,
    applicable_set_digest: str | None=None,
    input_set_digest: str | None=None,
    scope_ids: list[str] | None=None,
    ignored_cache_fields: list[str] | None=None,
    publication_pointers_preserved: bool=True,
    mutated_publication_pointers: list[str] | None=None,
    gate_result: dict[str, Any] | None=None,
    recovery_result: dict[str, Any] | None=None,
    defect_routing_result: dict[str, Any] | None=None,
    task_eligibility: dict[str, Any] | None=None,
    route_required: str | None=None,
) -> dict[str, Any]:
    return _page_payloads._blocked_page_payload(_OWNER, started=started, action=action, task_id=task_id, mode=mode, preview=preview, recommendation_only=recommendation_only, route=route, reason_code=reason_code, reason=reason, return_stage=return_stage, diagnostics=diagnostics, blocked_by=blocked_by, resume_ref=resume_ref, applicable_set_digest=applicable_set_digest, input_set_digest=input_set_digest, scope_ids=scope_ids, ignored_cache_fields=ignored_cache_fields, publication_pointers_preserved=publication_pointers_preserved, mutated_publication_pointers=mutated_publication_pointers, gate_result=gate_result, recovery_result=recovery_result, defect_routing_result=defect_routing_result, task_eligibility=task_eligibility, route_required=route_required)
_resolve_defect_routing_for_page = _bind_child(_page_route._resolve_defect_routing_for_page, _OWNER)

def handle_page_b_route_trigger(
    root: Path | str,
    request: dict[str, Any],
    *,
    execute_runner: Callable[[dict[str, Any], ch6_gate.Chapter6ExecutionHandle], dict[str, Any]] | None=None,
) -> dict[str, Any]:
    """Shared page execution / recovery / route service invoked by POST /api/knowledge/b-route."""
    return _page_trigger.handle_page_b_route_trigger(_OWNER, root, request, execute_runner=execute_runner)


def enforce_runtime_task_gate(
    root: Path | str,
    task_ids: list[int | str] | tuple[int | str, ...],
    *,
    mode: str='main',
    consumer: str='project_health_runtime',
) -> dict[str, Any]:
    """Live pre-flight gate invoked by project_health_runtime.py BEFORE snapshot or Godot launch."""
    return _runtime_task_gate.enforce_runtime_task_gate(_OWNER, root, task_ids, mode=mode, consumer=consumer)
_json_contains_exact_path = _bind_child(_manifest_tasks._json_contains_exact_path, _OWNER)
_collect_b_route_tasks_for_manifest = _bind_child(_manifest_tasks._collect_b_route_tasks_for_manifest, _OWNER)

def enforce_mvg_manifest_gate(root: Path | str, manifest_path: str, *, consumer: str='project_health_http_mvg') -> dict[str, Any]:
    """Pre-effect B-route gate for POST /api/knowledge/mvg-run before latest.json or Godot launch."""
    return _manifest_gate.enforce_mvg_manifest_gate(_OWNER, root, manifest_path, consumer=consumer)
_inspect_live_fabrication_and_self_done_flags = _bind_child(_real_entrypoints._inspect_live_fabrication_and_self_done_flags, _OWNER)

def _entrypoint_record(
    entrypoint: str,
    *,
    route: str,
    admitted: bool,
    reason_code: str | None,
    blocked_by: str | None,
    return_stage: str | None,
    applicable_set_digest: str | None,
    input_set_digest: str | None,
    scope_ids: list[str] | tuple[str, ...],
    live_flags: dict[str, bool] | None=None,
    route_required: str | None=None,
    extra: dict[str, Any] | None=None,
) -> dict[str, Any]:
    return _real_entrypoints._entrypoint_record(_OWNER, entrypoint, route=route, admitted=admitted, reason_code=reason_code, blocked_by=blocked_by, return_stage=return_stage, applicable_set_digest=applicable_set_digest, input_set_digest=input_set_digest, scope_ids=scope_ids, live_flags=live_flags, route_required=route_required, extra=extra)
_eval_cli_entrypoint = _bind_child(_real_entrypoints._eval_cli_entrypoint, _OWNER)
_eval_direct_entrypoint = _bind_child(_real_entrypoints._eval_direct_entrypoint, _OWNER)
_eval_resume_entrypoint = _bind_child(_resume_evaluation._eval_resume_entrypoint, _OWNER)
_eval_route_entrypoint = _bind_child(_route_evaluation._eval_route_entrypoint, _OWNER)

def evaluate_entrypoint_parity(root: Path | str, *, task_id: Any, operation: str | None=None) -> dict[str, Any]:
    """Evaluate normalized decision and pre-effect rejection parity across all 5 real entrypoints."""
    return _evaluate_report.evaluate_entrypoint_parity(_OWNER, root, task_id=task_id, operation=operation)
_find_operation_journal = _bind_child(_journal_lookup._find_operation_journal, _OWNER)

def verify_completed_apply_status_preservation(root: Path | str, *, operation_id: str, task_id: Any) -> dict[str, Any]:
    """Verify completed 3C/Stage-4/Stage-5 journal replay is a terminal no-op preserving newer live Task status."""
    return _completed_replay.verify_completed_apply_status_preservation(_OWNER, root, operation_id=operation_id, task_id=task_id)


def verify_incomplete_apply_raw_preimage_guard(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    """Verify interrupted/in_progress journal checks exact raw preimage digest and halts with CONFLICT on drift."""
    return _incomplete_replay.verify_incomplete_apply_raw_preimage_guard(_OWNER, root, operation_id=operation_id)


def verify_projection_vs_irrelevant_change(root: Path | str, *, task_id: Any, baseline_input_set: dict[str, Any]) -> dict[str, Any]:
    """Compare baseline InputSet against live InputSet to separate projection drift from irrelevant changes."""
    return _win_projection.verify_projection_vs_irrelevant_change(_OWNER, root, task_id=task_id, baseline_input_set=baseline_input_set)
_artifact_matches_task_or_scopes = _bind_child(_pending_artifacts._artifact_matches_task_or_scopes, _OWNER)
_scan_unresolved_relevant_pending_artifacts = _bind_child(_pending_artifacts._scan_unresolved_relevant_pending_artifacts, _OWNER)

def verify_shared_task_union_scope_and_pending_guard(root: Path | str, *, task_id: Any, operation: str | None=None) -> dict[str, Any]:
    """Read-only zero-write verifier that shared Task covers union scope_ids and blocks on unresolved pending/contention."""
    return _shared_scope_gate.verify_shared_task_union_scope_and_pending_guard(_OWNER, root, task_id=task_id, operation=operation)
_extract_dev_cli_subcommands = _bind_child(_handoff_report._extract_dev_cli_subcommands, _OWNER)
_verify_consumer_wiring = _bind_child(_handoff_report._verify_consumer_wiring, _OWNER)

def build_epic3_to_epic4_handoff(root: Path | str, *, task_ids: list[int | str] | None=None) -> dict[str, Any]:
    """Build an honest Epic 3 -> Epic 4 handoff summary dynamically verifying consumers, CLI, Skills, and docs."""
    return _handoff_report.build_epic3_to_epic4_handoff(_OWNER, root, task_ids=task_ids)
