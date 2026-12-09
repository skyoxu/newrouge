"""Governed Story 5.8 default-B switch, isolated rehearsal, compensation, and verification service.

Transitions new-work default_route from "A" to "B" via the shared B-route
journal, commit intent, formal receipt, and catalog-last publication pipeline
(`OP-b-route-default-switch-58`), while keeping frozen legacy A boundedly
operable (`a_write_allowed=True`, `a_write_compatibility_retired=False`) and
preserving all B-origin tasks, live Task statuses, and post-edits.

Invariants:
- Exclusively uses `_b_route_codec.strict_json_loads` (zero private `json.loads`).
- Rehearsal executes strictly inside an isolated temporary workspace and never
  mutates live `catalog.v1.json`, `policy.v1.json`, or Knowledge publish pointers.
- `verify_default_switch` is strictly read-only on `--root` and clean-clone safe.
- `a_write_compatibility_retired`, `runtime_verified`, `whole_game_accepted`, and
  `publish_pointer_mutated` remain `False`.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import base64
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from functools import wraps
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

import _b_route_adoption as adoption
import _b_route_adoption_review as review
import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_recovery
import _b_route_codec as codec
import _b_route_default_switch_frozen_origin_boundary as _frozen_origin_boundary
import _b_route_default_switch_operation_views as _operation_views
import _b_route_default_switch_post_switch_enforcement as _post_switch_enforcement
import _b_route_default_switch_rehearsal_boundary as _rehearsal_boundary
import _b_route_default_switch_rehearsal_workspace as _rehearsal_workspace
import _b_route_default_switch_saved_switch as _saved_switch
import _b_route_default_switch_switch_apply as _switch_apply
import _b_route_default_switch_switch_build as _switch_build
import _b_route_default_switch_switch_compensation_probe as _switch_compensation_probe
import _b_route_default_switch_switch_diagnostics as _switch_diagnostics
import _b_route_default_switch_switch_doc_sync as _switch_doc_sync
import _b_route_default_switch_switch_output_paths as _switch_output_paths
import _b_route_default_switch_switch_policy as _switch_policy
import _b_route_default_switch_switch_prerequisites as _switch_prerequisites
import _b_route_default_switch_switch_record as _switch_record
import _b_route_default_switch_switch_rehearsal as _switch_rehearsal
import _b_route_default_switch_switch_reports as _switch_reports
import _b_route_default_switch_switch_request as _switch_request
import _b_route_default_switch_switch_reservation as _switch_reservation
import _b_route_default_switch_switch_verification as _switch_verification
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_commit as commit
import _b_route_commit_projection as projection
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_knowledge_projection as knowledge_projection
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_reward_dual_path_evidence as dual_path
import _b_route_task_resolver as task_resolver
import _planning_apply_journal as journal


from _b_route_default_switch_switch_contract_fields import (
    PRODUCER, OPERATION_SCHEMA, REQUEST_SCHEMA, REHEARSAL_RECEIPT_SCHEMA, SWITCH_RECORD_SCHEMA,
    VERIFY_REPORT_SCHEMA, DEFAULT_OPERATION_ID, TARGET_SCOPE, CONTRACT_VERSION, POLICY_PATH,
    ORIGINS_PATH, CATALOG_PATH, SWITCH_COMMIT_PATH, SWITCH_RECORD_PATH, REWARD_DUAL_PATH_EVIDENCE_PATH,
    ADR_0040_PATH, CHAPTER3_TASK_SCOPE_PATH, DEFAULT_REHEARSAL_LOG_PATH, OWNING_DOC_PATH,
    EXPECTED_B_TASK_IDS, PRESERVED_LEGACY_REF_TASK_IDS, EXPECTED_PLAN_ID,
    PROTECTED_KNOWLEDGE_POINTERS, E2E_PREREQ_FILES, STATIC_INVARIANTS, FLAGS,
)

ALLOWED_A_OPERATIONS: tuple[str, ...] = (
    "resume-task",
    "chapter6-route",
    "run-single-task-chapter6",
)


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.CONTENT,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _switch_diagnostics._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)


def _fail(
    code: codec.ReasonCode,
    expected: Any,
    actual: Any,
    *,
    entity_id: str | None = None,
    resume_ref: str | None = None,
    stage: codec.Stage = codec.Stage.BUNDLE,
) -> None:
    return _switch_diagnostics._fail(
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
    return _switch_diagnostics._require(
        _OWNER, condition, expected, actual, code, entity_id=entity_id, resume_ref=resume_ref,
        stage=stage,
    )


def _read_bytes(root: Path, relative: str, *, optional: bool = False) -> bytes | None:
    return _switch_diagnostics._read_bytes(_OWNER, root, relative, optional=optional)


def _read_json(root: Path, relative: str, *, optional: bool = False) -> tuple[bytes | None, Any]:
    return _switch_diagnostics._read_json(_OWNER, root, relative, optional=optional)
_pointer_snapshot = _bind_child(_switch_diagnostics._pointer_snapshot, _OWNER)
_governance_snapshot = _bind_child(_switch_diagnostics._governance_snapshot, _OWNER)


def compute_rehearsal_binding_digest(
    candidate_policy: dict[str, Any],
    *,
    target_scope: str = TARGET_SCOPE,
    contract_version: str = CONTRACT_VERSION,
) -> str:
    """Bind rehearsal eligibility to canonical candidate policy, target scope, and contract version."""
    return _switch_policy.compute_rehearsal_binding_digest(
        _OWNER, candidate_policy, target_scope=target_scope, contract_version=contract_version,
    )


def build_candidate_policy(
    root: Path | str,
    *,
    current_policy_doc: dict[str, Any] | None = None,
    target_default_route: str = "B",
    a_write_allowed: bool = True,
    allowed_a_operations: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Construct canonical candidate policy.v1.json advancing policy_revision by +1."""
    return _switch_policy.build_candidate_policy(
        _OWNER, root, current_policy_doc=current_policy_doc, target_default_route=target_default_route,
        a_write_allowed=a_write_allowed, allowed_a_operations=allowed_a_operations,
    )
_policy_scope_ids = _bind_child(_switch_policy._policy_scope_ids, _OWNER)


_ACTIVE_REHEARSAL_ROOTS: set[Path] = set()


@contextmanager
def _active_rehearsal_workspace(root: Path):
    yield from _rehearsal_boundary._active_rehearsal_workspace(_OWNER, root)
_relation_for = _bind_child(_rehearsal_boundary._relation_for, _OWNER)
_relation_for_committed = _bind_child(_rehearsal_boundary._relation_for_committed, _OWNER)
_check_real_windows_godot_evidence = _bind_child(_switch_prerequisites._check_real_windows_godot_evidence, _OWNER)


def check_prerequisites(
    root: Path | str,
    *,
    include_alignment_probes: bool = True,
) -> dict[str, Any]:
    """AC-1: Re-verify Stories 4.9, 4.10, 5.7, zero overlapping pending ops, and exact before digests."""
    return _switch_prerequisites.check_prerequisites(
        _OWNER, root, include_alignment_probes=include_alignment_probes,
    )


def verify_frozen_a_and_b_origin_boundary(
    root: Path | str,
    *,
    candidate_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """AC-2: Re-verify frozen-A refs, B-origin tasks 134/135, live Task statuses, and anti-downgrade."""
    return _frozen_origin_boundary.verify_frozen_a_and_b_origin_boundary(
        _OWNER, root, candidate_policy=candidate_policy,
    )
_copy_if_exists = _bind_child(_rehearsal_workspace._copy_if_exists, _OWNER)
_materialize_isolated_governance_workspace = _bind_child(_rehearsal_workspace._materialize_isolated_governance_workspace, _OWNER)


def build_switch_request(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    action: str = "switch_default_to_b",
    candidate_policy: dict[str, Any] | None = None,
    rehearsal_receipt_ref: str | None = None,
    rehearsal_receipt_digest: str | None = None,
    compensates: dict[str, Any] | None = None,
    consumer_alignment_ok: bool = True,
    e2e_recovery_ready: bool = True,
) -> dict[str, Any]:
    """Build a schema-valid policy-switch or policy-compensation request bound to exact live before digests."""
    return _switch_request.build_switch_request(
        _OWNER, root, operation_id=operation_id, action=action, candidate_policy=candidate_policy,
        rehearsal_receipt_ref=rehearsal_receipt_ref, rehearsal_receipt_digest=rehearsal_receipt_digest,
        compensates=compensates, consumer_alignment_ok=consumer_alignment_ok,
        e2e_recovery_ready=e2e_recovery_ready,
    )


def build(
    root: Path | str,
    request: dict[str, Any],
    *,
    read_operation_id: str | None = None,
) -> tuple[adoption.Snapshot, dict[str, Any]]:
    """Validate policy-switch/compensation request against live authority and freeze targets."""
    return _switch_build.build(_OWNER, root, request, read_operation_id=read_operation_id)
_op_result = _bind_child(_operation_views._op_result, _OWNER)
_public = _bind_child(_operation_views._public, _OWNER)


def _run_prepare_or_reserve(root: Path, operation_id: str, request_raw: bytes, *, reserve_only: bool = False) -> dict[str, Any]:
    return _switch_reservation._run_prepare_or_reserve(
        _OWNER, root, operation_id, request_raw, reserve_only=reserve_only,
    )


@_public
def prepare(root: Path | str, *, operation_id: str, request: dict[str, Any] | bytes) -> dict[str, Any]:
    return _switch_reservation.prepare(_OWNER, root, operation_id=operation_id, request=request)


@_public
def reserve(root: Path | str, *, operation_id: str) -> dict[str, Any]:
    return _switch_reservation.reserve(_OWNER, root, operation_id=operation_id)


@contextmanager
def commit_context(root: Path, *, operation_id: str):
    """Initial apply admission context for shared _b_route_commit.execute."""
    yield from _switch_reservation.commit_context(_OWNER, root, operation_id=operation_id)


def verify_saved(root: Path, envelope: dict[str, Any]) -> None:
    """Re-verify saved policy_switch operation envelope during unfinished commit/recover."""
    return _saved_switch.verify_saved(_OWNER, root, envelope)


def verify_observations(
    root: Path,
    envelope: dict[str, Any],
    intent: dict[str, Any],
    *,
    facts,
    published: bool = False,
) -> None:
    """Verify frozen commit.json observations and sealed policy target bytes."""
    return _saved_switch.verify_observations(
        _OWNER, root, envelope, intent, facts=facts, published=published,
    )
_execute_commit_lifecycle = _bind_child(_switch_reports._execute_commit_lifecycle, _OWNER)


def _write_non_reserved_log_json(root: Path, log_rel: str, payload: dict[str, Any], *, overwrite: bool = False) -> Path:
    return _switch_reports._write_non_reserved_log_json(_OWNER, root, log_rel, payload, overwrite=overwrite)


def run_isolated_rehearsal(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    candidate_policy: dict[str, Any] | None = None,
    rehearsal_log_path: str | None = None,
    overwrite_log: bool = False,
) -> dict[str, Any]:
    """AC-3: Isolated switch + post-edit/status + governed compensation rehearsal.

    Never mutates live `catalog.v1.json`, `policy.v1.json`, or Knowledge pointers.
    """
    return _switch_rehearsal.run_isolated_rehearsal(
        _OWNER, root, operation_id=operation_id, candidate_policy=candidate_policy,
        rehearsal_log_path=rehearsal_log_path, overwrite_log=overwrite_log,
    )


def build_default_switch_record(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    rehearsal_binding_digest: str,
    rehearsal_log_path: str | None = DEFAULT_REHEARSAL_LOG_PATH,
    rehearsal_log_raw_digest: str | None = None,
) -> dict[str, Any]:
    """Construct compact versioned summary docs/planning/b-route/default-switch-record.v1.json."""
    return _switch_record.build_default_switch_record(
        _OWNER, root, operation_id=operation_id, rehearsal_binding_digest=rehearsal_binding_digest,
        rehearsal_log_path=rehearsal_log_path, rehearsal_log_raw_digest=rehearsal_log_raw_digest,
    )
_write_switch_record_under_boundary = _bind_child(_switch_record._write_switch_record_under_boundary, _OWNER)
_extract_rehearsal_ref_from_commit = _bind_child(_switch_record._extract_rehearsal_ref_from_commit, _OWNER)


def apply_default_switch(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    rehearsal_log_path: str | None = DEFAULT_REHEARSAL_LOG_PATH,
    write_record: bool = True,
    include_alignment_probes: bool = True,
) -> dict[str, Any]:
    """AC-1..AC-4: Re-verify prereqs + boundary, run isolated rehearsal, and commit live switch."""
    return _switch_apply.apply_default_switch(
        _OWNER, root, operation_id=operation_id, rehearsal_log_path=rehearsal_log_path,
        write_record=write_record, include_alignment_probes=include_alignment_probes,
    )
_verify_post_switch_enforcement_probes = _bind_child(_post_switch_enforcement._verify_post_switch_enforcement_probes, _OWNER)
_verify_docs_and_skills_sync = _bind_child(_switch_doc_sync._verify_docs_and_skills_sync, _OWNER)


def verify_default_switch(
    root: Path | str,
    *,
    record_path: str = SWITCH_RECORD_PATH,
    run_isolated_probes: bool = True,
) -> dict[str, Any]:
    """Read-only Story 5.8 default-B switch verifier (clean-clone safe, zero live mutation)."""
    return _switch_verification.verify_default_switch(
        _OWNER, root, record_path=record_path, run_isolated_probes=run_isolated_probes,
    )
_run_post_switch_compensation_probe = _bind_child(_switch_compensation_probe._run_post_switch_compensation_probe, _OWNER)


def validate_rehearsal_log_path(
    root: Path | str,
    log_rel: Any,
    *,
    require_non_existing: bool = True,
) -> tuple[Path, str, Path]:
    """Validate optional --rehearsal-log path strictly under non-reserved logs/**/*.json."""
    return _switch_output_paths.validate_rehearsal_log_path(
        _OWNER, root, log_rel, require_non_existing=require_non_existing,
    )


def validate_switch_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    return _switch_output_paths.validate_switch_report_path(_OWNER, root, report_rel)


def write_switch_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json without overwrite."""
    return _switch_output_paths.write_switch_report(_OWNER, root, report_rel, payload)
