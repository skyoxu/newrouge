"""Read-only unified A-exit eligibility gate and post-allow drift re-verification service (Story 5.9).

Evaluates whether legacy A-route write compatibility is eligible for retirement
strictly from current repository authorities without mutating any policy,
catalog, origins, Taskmaster triplet, gameplay source, or Knowledge publish
pointer.

Key invariants:
- Strictly read-only (`read_only=True`); never executes revocation, never deletes
  legacy code, and never mutates `policy.v1.json`, `catalog.v1.json`,
  `task-origins.v1.json`, or `.taskmaster/tasks/*.json`.
- Exclusively uses `_b_route_codec.strict_json_loads` (zero private `json.loads`).
- Accurately distinguishes `allowed`, `blocked`, `unknown`, and `stale` (on
  post-allow drift during `--reconsume` / `prior_eligibility` re-verification).
- Anti-bypass: legacy `status == "done"` alone NEVER proves new B obligations or
  clears unmigrated A scopes; deleting tasks or origins relative to
  `policy.frozen_a_refs` snapshots is immediately caught; missing or corrupt
  authority/evidence is NEVER treated as zero active A.
- Designed to be invoked directly by Story 5.10's governed writer at its real
  apply boundary with `prior_eligibility=...` and `require_scope_leases=True`.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from contextlib import nullcontext
from copy import deepcopy
import json
import os
import threading
from pathlib import Path
from typing import Any

import _b_route_codec as codec
import _b_route_a_exit_gate_exit_b_origin_proofs as _exit_b_origin_proofs
import _b_route_a_exit_gate_exit_catalog_publications as _exit_catalog_publications
import _b_route_a_exit_gate_exit_closure_proofs as _exit_closure_proofs
import _b_route_a_exit_gate_exit_evaluation as _exit_evaluation
import _b_route_a_exit_gate_exit_evaluation_scope as _exit_evaluation_scope
import _b_route_a_exit_gate_exit_frozen_inventory as _exit_frozen_inventory
import _b_route_a_exit_gate_exit_io_and_leases as _exit_io_and_leases
import _b_route_a_exit_gate_exit_prior_eligibility as _exit_prior_eligibility
import _b_route_a_exit_gate_exit_public_gate as _exit_public_gate
import _b_route_a_exit_gate_exit_recovery_evidence as _exit_recovery_evidence
import _b_route_a_exit_gate_exit_report_paths as _exit_report_paths
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_protection as protection
import _b_route_records as records
import _planning_apply_journal as journal


SCHEMA_VERSION = "newrouge.b-route-a-exit-gate.v1"
CLOSURE_PROOF_SCHEMA = "newrouge.b-route-a-exit-closure-proof.v1"

POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
SWITCH_RECORD_PATH = "docs/planning/b-route/default-switch-record.v1.json"
REWARD_DUAL_PATH_EVIDENCE_PATH = "docs/planning/b-route/reward-dual-path-evidence.v1.json"
ADR_0040_PATH = "docs/adr/ADR-0040-b-route-stages-authority-and-activation.md"
E2E_MATRIX_MODULE_PATH = "scripts/python/_b_route_e2e_fault_matrix.py"
OWNING_DOC_PATH = "docs/workflows/b-route-a-exit-gate.md"

TRIPLET: dict[str, str] = {
    "master": ".taskmaster/tasks/tasks.json",
    "back": ".taskmaster/tasks/tasks_back.json",
    "gameplay": ".taskmaster/tasks/tasks_gameplay.json",
}

PROTECTED_KNOWLEDGE_POINTERS: tuple[str, ...] = (
    "knowledge/indexes/current.json",
    "knowledge/indexes/last-known-good.json",
)

POLICY_TARGET_SCOPE = "policy:default"

STATIC_INVARIANTS: dict[str, bool] = {
    "read_only": True,
    "is_revocation_receipt": False,
    "actual_revocation_executed": False,
    "code_cleanup_proven": False,
    "policy_mutated": False,
    "catalog_mutated": False,
    "origins_mutated": False,
    "tasks_mutated": False,
    "publish_pointer_mutated": False,
    "a_write_compatibility_retired": False,
    "runtime_verified": False,
    "whole_game_accepted": False,
    "out_of_scope_future_flows_forced": False,
    "legacy_done_alone_proves_b_obligations": False,
    "cached_allow_authorized": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _exit_io_and_leases._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)


def _safe_read_bytes(root: Path, rel: str, *, optional: bool = False) -> tuple[bytes | None, dict[str, Any] | None]:
    return _exit_io_and_leases._safe_read_bytes(_OWNER, root, rel, optional=optional)


def _safe_read_json(root: Path, rel: str, *, optional: bool = False) -> tuple[bytes | None, Any, dict[str, Any] | None]:
    return _exit_io_and_leases._safe_read_json(_OWNER, root, rel, optional=optional)
_normalize_ref_path = _bind_child(_exit_io_and_leases._normalize_ref_path, _OWNER)


def _validate_formal_record(
    data: bytes | str | dict[str, Any],
    *,
    path: str,
    expected_schema: str | None = None,
) -> records.RecordValidation:
    return _exit_io_and_leases._validate_formal_record(
        _OWNER, data, path=path, expected_schema=expected_schema,
    )
_lease_scopes = _bind_child(_exit_io_and_leases._lease_scopes, _OWNER)
_load_exit_closure_proofs = _bind_child(_exit_closure_proofs._load_exit_closure_proofs, _OWNER)
_index_catalog_publications = _bind_child(_exit_catalog_publications._index_catalog_publications, _OWNER)
_load_frozen_a_inventory = _bind_child(_exit_frozen_inventory._load_frozen_a_inventory, _OWNER)
_verify_b_origin_entry = _bind_child(_exit_b_origin_proofs._verify_b_origin_entry, _OWNER)
_load_prior_eligibility = _bind_child(_exit_prior_eligibility._load_prior_eligibility, _OWNER)
_check_recovery_and_migration_proofs = _bind_child(_exit_recovery_evidence._check_recovery_and_migration_proofs, _OWNER)


_INFLIGHT_STATIC_ALIGN_CACHE: dict[tuple[str, str | None, str | None, str | None], tuple[bool, dict[str, Any], list[dict[str, Any]]]] = {}
_TRIPLET_PROJECTION_CACHE: dict[tuple[str, str, str], tuple[dict[int, str], dict[str, str], str]] = {}
# Guards _INFLIGHT_STATIC_ALIGN_CACHE and _TRIPLET_PROJECTION_CACHE.
_EXIT_GATE_CACHE_LOCK = threading.RLock()


def _evaluate_unlocked(
    root_path: Path,
    *,
    prior_doc: dict[str, Any] | None,
    prior_ref: str | None,
    prior_err: dict[str, Any] | None,
    scope_leases_acquired: bool,
    inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    return _exit_evaluation_scope._evaluate_unlocked(
        _OWNER, root_path, prior_doc=prior_doc, prior_ref=prior_ref, prior_err=prior_err,
        scope_leases_acquired=scope_leases_acquired,
        inflight_before_candidates=inflight_before_candidates,
    )


def _evaluate_unlocked_inner(
    root_path: Path,
    *,
    prior_doc: dict[str, Any] | None,
    prior_ref: str | None,
    prior_err: dict[str, Any] | None,
    scope_leases_acquired: bool,
    inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    return _exit_evaluation._evaluate_unlocked_inner(
        _OWNER, root_path, prior_doc=prior_doc, prior_ref=prior_ref, prior_err=prior_err,
        scope_leases_acquired=scope_leases_acquired,
        inflight_before_candidates=inflight_before_candidates,
    )


def evaluate_a_exit_eligibility(
    root: Path | str,
    *,
    prior_eligibility: dict[str, Any] | str | Path | None = None,
    require_scope_leases: bool = False,
    _leases_already_held: bool = False,
    _inflight_before_candidates: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Unified read-only A-exit eligibility gate and Story 5.10 apply-boundary re-check API."""
    return _exit_public_gate.evaluate_a_exit_eligibility(
        _OWNER, root, prior_eligibility=prior_eligibility, require_scope_leases=require_scope_leases,
        _leases_already_held=_leases_already_held,
        _inflight_before_candidates=_inflight_before_candidates,
    )


GATE_RESERVED_REPORT_PREFIXES: tuple[str, ...] = (
    "logs/b-route",
    "logs/ci/b-route-protection",
    "logs/ci/b-route-source",
    "logs/ci/capability-planning",
    *alignment.ALIGNMENT_RESERVED_REPORT_PREFIXES,
)
_is_gate_reserved_report_path = _bind_child(_exit_report_paths._is_gate_reserved_report_path, _OWNER)


def validate_gate_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    return _exit_report_paths.validate_gate_report_path(_OWNER, root, report_rel)


def write_gate_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    return _exit_report_paths.write_gate_report(_OWNER, root, report_rel, payload)


def _audit_live_exit_consumer_alignment(root_path, *, probe_temp_contracts):
    return alignment.audit_b_route_consumer_alignment(root_path, probe_temp_contracts=probe_temp_contracts)
