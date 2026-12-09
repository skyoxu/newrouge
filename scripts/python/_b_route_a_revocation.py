"""Governed Story 5.10 conditional A-write revocation, bounded block, and completion truth service.

Enforces real-time Story 5.9 unified A-exit eligibility gate re-verification under shared
business scope leases at the actual apply boundary before revoking `a_write_allowed` via
the shared B-route journal, commit intent, minimal formal receipt, and catalog-last
publication pipeline.

Key invariants:
- Exclusively uses `_b_route_codec.strict_json_loads` (zero private `json.loads`).
- Never mutates live `policy.v1.json`, `catalog.v1.json`, `task-origins.v1.json`,
  `.taskmaster/tasks/*.json`, or Knowledge publish pointers when Story 5.9 returns
  `blocked`, `unknown`, `stale`, or contended leases (`lock_contended=True`).
- The policy journal NEVER deletes `.py`/`.cs`/`.gd` source files (`journal_deletes_source_code=False`).
- Policy compensation NEVER claims automatic source-code restoration
  (`automatic_source_code_restoration=False`).
- Story 5.10 completion (`story_5_10_completed` / `a_write_compatibility_retired`) requires
  ALL THREE live requirements to be genuinely satisfied:
  (1) `policy_revocation_committed`,
  (2) `legacy_write_code_cleanup_verified`,
  (3) `historical_read_access_verified`.
  Story 5.9 gate pass NEVER substitutes for Story 5.10 completion.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import ast
import base64
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from dataclasses import replace
from functools import wraps
import json
import os
from pathlib import Path
from typing import Any

import _b_route_a_exit_gate as a_exit_gate
import _b_route_adoption as adoption
import _b_route_adoption_review as review
import _b_route_chapter6_gate as ch6_gate
import _b_route_codec as codec
import _b_route_a_revocation_revocation_apply as _revocation_apply
import _b_route_a_revocation_revocation_build as _revocation_build
import _b_route_a_revocation_revocation_compensation_scope as _revocation_compensation_scope
import _b_route_a_revocation_revocation_completion as _revocation_completion
import _b_route_a_revocation_revocation_enforcement as _revocation_enforcement
import _b_route_a_revocation_revocation_existing_receipt as _revocation_existing_receipt
import _b_route_a_revocation_revocation_gate_binding as _revocation_gate_binding
import _b_route_a_revocation_revocation_historical_origins as _revocation_historical_origins
import _b_route_a_revocation_revocation_io_and_diagnostics as _revocation_io_and_diagnostics
import _b_route_a_revocation_revocation_operation_view as _revocation_operation_view
import _b_route_a_revocation_revocation_pointer_snapshot as _revocation_pointer_snapshot
import _b_route_a_revocation_revocation_public_inspection as _revocation_public_inspection
import _b_route_a_revocation_revocation_recovery_and_report as _revocation_recovery_and_report
import _b_route_a_revocation_revocation_requests as _revocation_requests
import _b_route_a_revocation_revocation_reservation as _revocation_reservation
import _b_route_a_revocation_revocation_saved_observations as _revocation_saved_observations
import _b_route_a_revocation_revocation_saved_transition as _revocation_saved_transition
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_entrypoint_parity as entrypoint_parity
import _b_route_knowledge_projection as knowledge_projection
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal

from _b_route_a_revocation_revocation_contract_fields import (
    PRODUCER, OPERATION_SCHEMA, REQUEST_SCHEMA, REPORT_SCHEMA, COMPLETION_SCHEMA, DEFAULT_OPERATION_ID,
    TARGET_SCOPE, CONTRACT_VERSION, POLICY_PATH, ORIGINS_PATH, CATALOG_PATH, ADR_0040_PATH,
    REWARD_DUAL_PATH_EVIDENCE_PATH, SPRINT_STATUS_PATH, OWNING_DOC_PATH, REVOKED_ALLOWED_A_OPERATIONS,
    ACTIVE_A_OPERATIONS, EXPECTED_B_TASK_IDS, PROTECTED_KNOWLEDGE_POINTERS, SOURCE_CODE_SUFFIXES,
    LEGACY_A_WRITE_COMPAT_AUDIT_TARGETS, FLAGS, STATIC_SAFETY_INVARIANTS,
)

def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _revocation_io_and_diagnostics._diag(
        _OWNER, code, stage, entity_id, expected, actual, resume_ref,
    )

def _fail(
    code: codec.ReasonCode,
    expected: Any,
    actual: Any,
    *,
    entity_id: str | None = None,
    resume_ref: str | None = None,
    stage: codec.Stage = codec.Stage.BUNDLE,
) -> None:
    return _revocation_io_and_diagnostics._fail(
        _OWNER, code, expected, actual, entity_id=entity_id, resume_ref=resume_ref, stage=stage,
    )

def _require(
    condition: bool,
    expected: Any,
    actual: Any,
    code: codec.ReasonCode = codec.ReasonCode.CONFLICT,
    *,
    entity_id: str | None = None,
    resume_ref: str | None = None,
    stage: codec.Stage = codec.Stage.BUNDLE,
) -> None:
    return _revocation_io_and_diagnostics._require(
        _OWNER, condition, expected, actual, code, entity_id=entity_id, resume_ref=resume_ref,
        stage=stage,
    )

def _read_bytes(root: Path, relative: str, *, optional: bool = False) -> bytes | None:
    return _revocation_io_and_diagnostics._read_bytes(_OWNER, root, relative, optional=optional)

def _read_json(root: Path, relative: str, *, optional: bool = False) -> tuple[bytes | None, Any]:
    return _revocation_io_and_diagnostics._read_json(_OWNER, root, relative, optional=optional)
_policy_scope_ids = _bind_child(_revocation_io_and_diagnostics._policy_scope_ids, _OWNER)
_revocation_scope_ids = _bind_child(_revocation_io_and_diagnostics._revocation_scope_ids, _OWNER)

from _b_route_a_revocation_revocation_pending_identity import (EMPTY_ACTIVE_OP_STATE_DIGEST)
_pointer_snapshot = _bind_child(_revocation_pointer_snapshot._pointer_snapshot, _OWNER)
_protected_state_snapshot = _bind_child(_revocation_pointer_snapshot._protected_state_snapshot, _OWNER)

def _reject_source_or_non_policy_targets(targets: Any, *, operation_id: str | None = None) -> None:
    """Strictly forbid using the policy revocation journal to delete or touch source code."""
    return _revocation_compensation_scope._reject_source_or_non_policy_targets(
        _OWNER, targets, operation_id=operation_id,
    )
_relation_for = _bind_child(_revocation_compensation_scope._relation_for, _OWNER)
_extract_compensates_relation = _bind_child(_revocation_compensation_scope._extract_compensates_relation, _OWNER)

def build_revocation_candidate_policy(
    root: Path | str,
    *,
    current_policy_doc: dict[str, Any] | None = None,
    action: str = "revoke_a_write_compatibility",
) -> dict[str, Any]:
    """Construct canonical candidate policy.v1.json advancing policy_revision by +1."""
    return _revocation_requests.build_revocation_candidate_policy(
        _OWNER, root, current_policy_doc=current_policy_doc, action=action,
    )

def build_revocation_request(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    action: str = "revoke_a_write_compatibility",
    gate_report: dict[str, Any] | None = None,
    prior_eligibility_ref: str | None = None,
    compensates: dict[str, Any] | None = None,
    candidate_policy: dict[str, Any] | None = None,
    extra_targets: list[Any] | None = None,
) -> dict[str, Any]:
    """Build a schema-valid reviewed Story 5.10 policy revocation or compensation request."""
    return _revocation_requests.build_revocation_request(
        _OWNER, root, operation_id=operation_id, action=action, gate_report=gate_report,
        prior_eligibility_ref=prior_eligibility_ref, compensates=compensates,
        candidate_policy=candidate_policy, extra_targets=extra_targets,
    )
_authority_map_without_pending = _bind_child(_revocation_requests._authority_map_without_pending, _OWNER)

def _verify_live_gate_for_revocation(
    root: Path,
    *,
    operation_id: str,
    request: dict[str, Any],
    read_operation_id: str | None = None,
    gate_report: dict[str, Any] | None = None,
    require_scope_leases: bool = True,
    _leases_already_held: bool = False,
    _inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Re-verify Story 5.9 A-exit eligibility gate in real time under shared scope leases."""
    return _revocation_gate_binding._verify_live_gate_for_revocation(
        _OWNER, root, operation_id=operation_id, request=request, read_operation_id=read_operation_id,
        gate_report=gate_report, require_scope_leases=require_scope_leases,
        _leases_already_held=_leases_already_held,
        _inflight_before_candidates=_inflight_before_candidates,
    )

def build(
    root: Path | str,
    request: dict[str, Any],
    *,
    read_operation_id: str | None = None,
    gate_report: dict[str, Any] | None = None,
    require_scope_leases: bool = True,
    _leases_already_held: bool = False,
) -> tuple[adoption.Snapshot, dict[str, Any]]:
    """Validate reviewed revocation/compensation request and freeze immutable targets."""
    return _revocation_build.build(
        _OWNER, root, request, read_operation_id=read_operation_id, gate_report=gate_report,
        require_scope_leases=require_scope_leases, _leases_already_held=_leases_already_held,
    )
_op_result = _bind_child(_revocation_operation_view._op_result, _OWNER)
_public = _bind_child(_revocation_operation_view._public, _OWNER)
_check_existing_receipt_collision_or_clean_noop = _bind_child(_revocation_existing_receipt._check_existing_receipt_collision_or_clean_noop, _OWNER)

def _run_prepare_or_reserve(
    root: Path,
    operation_id: str,
    request_raw: bytes,
    *,
    reserve_only: bool = False,
    gate_report: dict[str, Any] | None = None,
    _leases_held: bool = False,
) -> dict[str, Any]:
    return _revocation_reservation._run_prepare_or_reserve(
        _OWNER, root, operation_id, request_raw, reserve_only=reserve_only, gate_report=gate_report,
        _leases_held=_leases_held,
    )

@_public
def prepare(
    root: Path | str,
    *,
    operation_id: str,
    request: dict[str, Any] | bytes,
    gate_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _revocation_reservation.prepare(
        _OWNER, root, operation_id=operation_id, request=request, gate_report=gate_report,
    )

@_public
def reserve(
    root: Path | str,
    *,
    operation_id: str,
    gate_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _revocation_reservation.reserve(_OWNER, root, operation_id=operation_id, gate_report=gate_report)

@contextmanager
def commit_context(root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute.

    Always re-verifies Story 5.9 A-exit eligibility in real time under shared
    business scope leases at the actual apply boundary (never trusting cached allow).
    """
    yield from _revocation_saved_transition.commit_context(_OWNER, root, operation_id=operation_id)

def verify_saved(root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved a_revocation operation envelope during unfinished commit/recover."""
    return _revocation_saved_transition.verify_saved(_OWNER, root, envelope)

def verify_observations(
    root: Path,
    envelope: dict[str, Any],
    intent: dict[str, Any],
    *,
    facts,
    published: bool = False,
) -> None:
    """Verify frozen commit.json observations and sealed policy target bytes."""
    return _revocation_saved_observations.verify_observations(
        _OWNER, root, envelope, intent, facts=facts, published=published,
    )
_pick_sample_legacy_a_task_id = _bind_child(_revocation_historical_origins._pick_sample_legacy_a_task_id, _OWNER)
_expected_historical_task_ids_from_governance = _bind_child(_revocation_historical_origins._expected_historical_task_ids_from_governance, _OWNER)

def _verify_historical_origin_readonly(
    root_path: Path,
    sample_tid: int,
    *,
    post_code_cleanup: bool = False,
    expect_revoked_policy: bool = False,
) -> dict[str, Any]:
    """Read-only verification of historical origin/triplet/authority records (with or without raw/*.bin archive)."""
    return _revocation_historical_origins._verify_historical_origin_readonly(
        _OWNER, root_path, sample_tid, post_code_cleanup=post_code_cleanup,
        expect_revoked_policy=expect_revoked_policy,
    )

def verify_post_revocation_enforcement(
    root: Path | str,
    *,
    legacy_a_task_id: int | None = None,
    b_task_id: int = 134,
) -> dict[str, Any]:
    """Read-only verification that all real write entrypoints reject A writes while keeping B & historical reads intact."""
    return _revocation_enforcement.verify_post_revocation_enforcement(
        _OWNER, root, legacy_a_task_id=legacy_a_task_id, b_task_id=b_task_id,
    )
_audit_legacy_write_code_cleanup = _bind_child(_revocation_completion._audit_legacy_write_code_cleanup, _OWNER)

def evaluate_story_5_10_completion(
    root: Path | str,
    *,
    sample_legacy_a_task_id: int | None = None,
) -> dict[str, Any]:
    """AC-6 3-requirement completion truth gate for Story 5.10.

    Requires ALL THREE live requirements to be genuinely true:
      1. policy_revocation_committed (`a_write_allowed == False` published in catalog.v1.json)
      2. legacy_write_code_cleanup_verified (zero remaining legacy-A write compatibility shims)
      3. historical_read_access_verified (read-only historical records/evidence intact)
    Story 5.9 gate pass NEVER substitutes for Story 5.10 completion.
    """
    return _revocation_completion.evaluate_story_5_10_completion(
        _OWNER, root, sample_legacy_a_task_id=sample_legacy_a_task_id,
    )
_check_sprint_status_bounded = _bind_child(_revocation_public_inspection._check_sprint_status_bounded, _OWNER)

def inspect_a_revocation(
    root: Path | str,
    *,
    prior_eligibility: dict[str, Any] | str | Path | None = None,
    require_scope_leases: bool = False,
) -> dict[str, Any]:
    """Strictly read-only inspection of Story 5.9 gate, live policy, and Story 5.10 completion truth."""
    return _revocation_public_inspection.inspect_a_revocation(
        _OWNER, root, prior_eligibility=prior_eligibility, require_scope_leases=require_scope_leases,
    )

def verify_bounded_block(
    root: Path | str,
    *,
    require_scope_leases: bool = True,
    inspected: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Strictly read-only verifier proving live repo bounded block (zero revocation, zero code deletion, default B intact)."""
    return _revocation_public_inspection.verify_bounded_block(
        _OWNER, root, require_scope_leases=require_scope_leases, inspected=inspected,
    )

def apply_a_revocation(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    action: str = "revoke_a_write_compatibility",
    prior_eligibility: dict[str, Any] | str | Path | None = None,
    compensates: dict[str, Any] | None = None,
    compensates_operation_id: str | None = None,
    extra_targets: list[Any] | None = None,
) -> dict[str, Any]:
    """Apply governed policy revocation or policy-only compensation under real-time 5.9 gate + shared leases."""
    return _revocation_apply.apply_a_revocation(
        _OWNER, root, operation_id=operation_id, action=action, prior_eligibility=prior_eligibility,
        compensates=compensates, compensates_operation_id=compensates_operation_id,
        extra_targets=extra_targets,
    )

def recover_a_revocation(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    inspect_only: bool = False,
) -> dict[str, Any]:
    """Inspect or recover an interrupted Story 5.10 revocation operation without overwriting post-edits."""
    return _revocation_recovery_and_report.recover_a_revocation(
        _OWNER, root, operation_id=operation_id, inspect_only=inspect_only,
    )

def validate_revocation_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path under non-reserved logs/**/*.json without overwrite."""
    return _revocation_recovery_and_report.validate_revocation_report_path(_OWNER, root, report_rel)

def write_revocation_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    return _revocation_recovery_and_report.write_revocation_report(_OWNER, root, report_rel, payload)

def _evaluate_live_a_exit_eligibility(*args, **kwargs):
    return a_exit_gate.evaluate_a_exit_eligibility(*args, **kwargs)
