"""Story 4.10 end-to-end Windows fault, shared-change, evidence authenticity,
and cross-surface parity verification matrix + Epic 4 -> Epic 5 handoff service.

Strictly read-only on the target repository root:
- Runs controlled real Windows lock contention (msvcrt.locking in real child
  processes terminated with taskkill /F /T) and 6-stage mid-lifecycle child
  exits/restarts strictly inside ephemeral temporary directories.
- Invokes the real Epic 2-4 producers, readers, gates, scope runner, evidence
  reuse, completion verdict, Knowledge projection, planning page, observability,
  and Story 4.9 consumer alignment audit.
- Uses _b_route_codec.strict_json_loads exclusively (zero private json.loads).
- Never modifies target repository authority files, never switches default B,
  never retires A write compatibility, never refreshes Knowledge implicitly,
  and never claims protocol fixture output as real Godot/C# Reward acceptance.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import contextlib
import copy
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import tempfile
import time
from typing import Any

import _b_route_chapter4_binding as ch4_binding
import _b_route_chapter5_readiness as ch5_b
import _b_route_chapter6_gate as ch6_gate
import _b_route_chapter6_recovery as ch6_rec
import _b_route_chapter7_slice as ch7_slice
import _b_route_codec as codec
import _b_route_e2e_fault_matrix_authenticity_suite as _authenticity_suite
import _b_route_e2e_fault_matrix_ch4_seed_fixture as _ch4_seed_fixture
import _b_route_e2e_fault_matrix_diagnostic_and_reference_inputs as _diagnostic_and_reference_inputs
import _b_route_e2e_fault_matrix_ephemeral_workspace as _ephemeral_workspace
import _b_route_e2e_fault_matrix_flow_ab_seed_fixture as _flow_ab_seed_fixture
import _b_route_e2e_fault_matrix_flow_evolution_suite as _flow_evolution_suite
import _b_route_e2e_fault_matrix_nonflow_and_integration_cases as _nonflow_and_integration_cases
import _b_route_e2e_fault_matrix_parallel_worker_tools as _parallel_worker_tools
import _b_route_e2e_fault_matrix_protocol_fixture_wiring as _protocol_fixture_wiring
import _b_route_e2e_fault_matrix_public_fault_matrix as _public_fault_matrix
import _b_route_e2e_fault_matrix_read_model_parity_suite as _read_model_parity_suite
import _b_route_e2e_fault_matrix_receipt_fixture as _receipt_fixture
import _b_route_e2e_fault_matrix_report_path_and_worker_routing as _report_path_and_worker_routing
import _b_route_e2e_fault_matrix_shared_scope_reconciliation as _shared_scope_reconciliation
import _b_route_e2e_fault_matrix_shared_scope_seed_fixture as _shared_scope_seed_fixture
import _b_route_e2e_fault_matrix_shared_scope_suite as _shared_scope_suite
import _b_route_e2e_fault_matrix_windows_acceptance_cases as _windows_acceptance_cases
import _b_route_e2e_fault_matrix_windows_fault_suite as _windows_fault_suite
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_commit as commit
import _b_route_completion_verdict as completion_verdict
import _b_route_consumer_alignment as alignment
import _b_route_defect_routing as defect_routing
import _b_route_entrypoint_parity as parity
import _b_route_evidence_reuse as evidence_reuse
import _b_route_impact_closure as impact_closure
import _b_route_input_set as input_set_mod
import _b_route_inventory as inventory
import _b_route_knowledge_projection as knowledge_projection
import _b_route_observability as observability
import _b_route_operation_scope as op_scope
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_scope_runner as scope_runner
import _b_route_task_resolver as task_resolver
import _b_route_verification_scope as verification_scope
import _planning_apply_journal as journal
from _mvg_manifest import manifest_sha256


SCHEMA_VERSION = "newrouge.b-route-e2e-fault-matrix.v1"
DIAGNOSTIC_KEYS = ("reason_code", "stage", "entity_id", "expected", "actual", "resume_ref")

INVARIANTS: dict[str, Any] = {
    "protocol_fixture_is_not_reward_gameplay_acceptance": True,
    "runtime_verified": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "implicit_global_refresh_performed": False,
    "mock_os_exception_claimed_as_windows_proof": False,
}

UNTESTED_WINDOWS_BOUNDARIES: tuple[str, ...] = (
    "hardware_power_loss_and_disk_controller_write_cache_flush",
    "windows_kernel_bugcheck_bsod_or_unexpected_host_reboot",
    "ntfs_filter_driver_antivirus_async_quarantine_or_volume_unplug",
    "bitlocker_volume_lock_or_smb_network_share_disconnect",
    "real_godot_451_windows_gui_input_and_csharp_reward_runtime",
)

EPIC5_DEFERRED_GATES: tuple[dict[str, Any], ...] = (
    {
        "gate_id": "reward_production_csharp_thin_adapter_and_controlled_command",
        "stories": ["5.1", "5.2", "5.3", "5.4", "5.5", "5.6"],
        "status": "pending_epic5",
        "description": (
            "Real Reward gap boundary, zero-Task 3B Reward adoption, incremental 3C "
            "binding, controlled production C# command, native Reward.tscn thin adapter, "
            "and continue/re-entry save recovery remain deferred to Epic 5."
        ),
    },
    {
        "gate_id": "reward_dual_path_real_windows_godot_csharp_evidence",
        "stories": ["5.2", "5.3", "5.7"],
        "status": "pending_epic5",
        "description": (
            "Dual-path real Windows Godot 4.5.1 + C# execution with genuine OS/engine "
            "InputEvent verification and independent manual signoff remains deferred to Epic 5."
        ),
    },
    {
        "gate_id": "conditional_default_b_switch_for_new_requirements",
        "stories": ["5.8"],
        "status": "pending_epic5",
        "description": (
            "Switching default_route from A to B for new requirements requires Epic 5 "
            "real Reward dual-path evidence and governed policy review."
        ),
    },
    {
        "gate_id": "independent_a_exit_gate_and_actual_revocation",
        "stories": ["5.9", "5.10", "5.11"],
        "status": "pending_epic5",
        "description": (
            "Independent A exit qualification, actual A write compatibility revocation, "
            "and compensation rollback closure remain deferred to Epic 5."
        ),
    },
)

SCRIPTS_PY = Path(__file__).resolve().parent
SCRIPTS_SC = SCRIPTS_PY.parent / "sc"


# ---------------------------------------------------------------------------
# Child process scripts (real Windows msvcrt lock & mid-stage exit harness)
# ---------------------------------------------------------------------------

from _b_route_e2e_fault_matrix_worker_programs import (
    _WIN_MSVCRT_LOCK_HOLDER_CODE, _STAGE_CHILD_RUNNER_CODE, _PARALLEL_WORKER_CODE,
    _PROTOCOL_FIXTURE_RUNNER_CODE,
)


# ---------------------------------------------------------------------------
# Generic helpers (strictly codec.strict_json_loads; never raw json.loads)
# ---------------------------------------------------------------------------

def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _diagnostic_and_reference_inputs._diag(
        _OWNER, code, stage, entity_id, expected, actual, resume_ref,
    )
_is_valid_six_field_diag = _bind_child(_diagnostic_and_reference_inputs._is_valid_six_field_diag, _OWNER)
_is_valid_obs_diag = _bind_child(_diagnostic_and_reference_inputs._is_valid_obs_diag, _OWNER)
_encoded_json = _bind_child(_diagnostic_and_reference_inputs._encoded_json, _OWNER)
_put_bytes = _bind_child(_diagnostic_and_reference_inputs._put_bytes, _OWNER)
_put_json = _bind_child(_diagnostic_and_reference_inputs._put_json, _OWNER)
_read_json = _bind_child(_diagnostic_and_reference_inputs._read_json, _OWNER)
_typed_ref = _bind_child(_diagnostic_and_reference_inputs._typed_ref, _OWNER)


def _canonical_ref(root: Path, schema_version: str, rel: str, entity_id: str, revision: int = 1) -> dict[str, Any]:
    return _diagnostic_and_reference_inputs._canonical_ref(
        _OWNER, root, schema_version, rel, entity_id, revision,
    )
_owned_ref = _bind_child(_diagnostic_and_reference_inputs._owned_ref, _OWNER)


def _four_parts(*, domain: bool = True, adapter: bool = True, binding: bool = True, scene: bool = False) -> list[dict[str, Any]]:
    return _diagnostic_and_reference_inputs._four_parts(
        _OWNER, domain=domain, adapter=adapter, binding=binding, scene=scene,
    )
_stage5_resp = _bind_child(_diagnostic_and_reference_inputs._stage5_resp, _OWNER)
_git = _bind_child(_ephemeral_workspace._git, _OWNER)
_ephemeral_temp_base = _bind_child(_ephemeral_workspace._ephemeral_temp_base, _OWNER)
_rmtree_readonly_safe = _bind_child(_ephemeral_workspace._rmtree_readonly_safe, _OWNER)


@contextlib.contextmanager
def _temp_workspace(prefix: str):
    return _ephemeral_workspace._temp_workspace(_OWNER, prefix)
_copy_repo_schemas_and_adr = _bind_child(_ephemeral_workspace._copy_repo_schemas_and_adr, _OWNER)
_kill_child_process_tree = _bind_child(_ephemeral_workspace._kill_child_process_tree, _OWNER)


def _run_stage_child(
    root: Path,
    *,
    action: str,
    op_id: str,
    arg_extra: str = "",
    crash_at: str = "NONE",
    ready_file: str = "NONE",
    timeout_sec: float = 90.0,
) -> tuple[int, dict[str, Any] | None, str]:
    return _parallel_worker_tools._run_stage_child(
        _OWNER, root, action=action, op_id=op_id, arg_extra=arg_extra, crash_at=crash_at,
        ready_file=ready_file, timeout_sec=timeout_sec,
    )
_start_parallel_workers = _bind_child(_parallel_worker_tools._start_parallel_workers, _OWNER)
_cleanup_parallel_workers = _bind_child(_parallel_worker_tools._cleanup_parallel_workers, _OWNER)


def _collect_parallel_workers(
    handles: dict[str, tuple[subprocess.Popen[Any], Path]],
    *,
    timeout_sec: float = 240.0,
) -> dict[str, dict[str, Any]]:
    return _parallel_worker_tools._collect_parallel_workers(_OWNER, handles, timeout_sec=timeout_sec)
_snapshot_tree_bytes = _bind_child(_parallel_worker_tools._snapshot_tree_bytes, _OWNER)
_file_sha = _bind_child(_parallel_worker_tools._file_sha, _OWNER)


# ---------------------------------------------------------------------------
# AC-1: Real Windows Lock Contention, Child Exit/Restart & 6-Stage Fault Points
# ---------------------------------------------------------------------------

_seed_chapter4_commit_workspace = _bind_child(_ch4_seed_fixture._seed_chapter4_commit_workspace, _OWNER)
_ac1_check_live_statuses_preserved = _bind_child(_windows_acceptance_cases._ac1_check_live_statuses_preserved, _OWNER)


def _ac1_check_readers_block_partial(ws: Path, *, probe_label: str = "ac1_partial_probe") -> dict[str, Any]:
    return _windows_acceptance_cases._ac1_check_readers_block_partial(_OWNER, ws, probe_label=probe_label)
_ac1_run_post_reserve_stage = _bind_child(_windows_acceptance_cases._ac1_run_post_reserve_stage, _OWNER)
_run_ac1_windows_fault_injection_matrix = _bind_child(_windows_fault_suite._run_ac1_windows_fault_injection_matrix, _OWNER)


# ---------------------------------------------------------------------------
# AC-2: Shared-Task Multi-Scope Join, Drift, Legacy Pending & Anti-Bypass
# ---------------------------------------------------------------------------

_seed_shared_scope_repo = _bind_child(_shared_scope_seed_fixture._seed_shared_scope_repo, _OWNER)
_reconcile_ac2_task_readiness = _bind_child(_shared_scope_reconciliation._reconcile_ac2_task_readiness, _OWNER)
_ac2_run_drift_parity_worker = _bind_child(_shared_scope_reconciliation._ac2_run_drift_parity_worker, _OWNER)
_run_ac2_shared_task_and_scope_drift_matrix = _bind_child(_shared_scope_suite._run_ac2_shared_task_and_scope_drift_matrix, _OWNER)


def _seed_flow_ab_git_repo(
    root: Path,
    source_root: Path,
    *,
    flow_b_implemented: bool = False,
    include_flow_b_in_manifest: bool = True,
    include_nonflow_plan: bool = False,
    nonflow_valid: bool = True,
    owner200_is_integration_owner: bool = True,
    shared_test_across_ac: bool = False,
) -> dict[str, Any]:
    """Seed a clean git repo for Story 4.1 -> 4.2 -> 4.3 -> 4.4 -> 4.5 end-to-end chains."""
    return _flow_ab_seed_fixture._seed_flow_ab_git_repo(
        _OWNER, root, source_root, flow_b_implemented=flow_b_implemented,
        include_flow_b_in_manifest=include_flow_b_in_manifest, include_nonflow_plan=include_nonflow_plan,
        nonflow_valid=nonflow_valid, owner200_is_integration_owner=owner200_is_integration_owner,
        shared_test_across_ac=shared_test_across_ac,
    )
_seal_receipt_doc = _bind_child(_receipt_fixture._seal_receipt_doc, _OWNER)


def _write_raw_trx(root: Path, run_dir_rel: str, step_id: str, selector: str, *, passed: int = 1, failed: int = 0, skipped: int = 0) -> str:
    return _receipt_fixture._write_raw_trx(
        _OWNER, root, run_dir_rel, step_id, selector, passed=passed, failed=failed, skipped=skipped,
    )


def _write_raw_gdunit_xml(root: Path, run_dir_rel: str, step_id: str, suite: str, *, tests: int = 1, failures: int = 0, skipped: int = 0) -> str:
    return _receipt_fixture._write_raw_gdunit_xml(
        _OWNER, root, run_dir_rel, step_id, suite, tests=tests, failures=failures, skipped=skipped,
    )


def _write_synthetic_real_receipt(
    root: Path,
    run_id: str,
    *,
    scope: dict[str, Any],
    manifest_rel: str,
    snapshot_digest: str,
    source_revision: str,
    executed_tests: list[dict[str, Any]],
    runtime_verified: bool = True,
    protocol_fixture_only: bool = False,
) -> str:
    return _receipt_fixture._write_synthetic_real_receipt(
        _OWNER, root, run_id, scope=scope, manifest_rel=manifest_rel, snapshot_digest=snapshot_digest,
        source_revision=source_revision, executed_tests=executed_tests,
        runtime_verified=runtime_verified, protocol_fixture_only=protocol_fixture_only,
    )
_write_verified_ch7_report = _bind_child(_receipt_fixture._write_verified_ch7_report, _OWNER)
_verify_integration_owner_and_nonflow_verdicts = _bind_child(_nonflow_and_integration_cases._verify_integration_owner_and_nonflow_verdicts, _OWNER)


# ---------------------------------------------------------------------------
# AC-3: Shared Change Affecting Flow A (implemented) + Out-of-Scope Flow B -> Flow B Moved In-Scope
# ---------------------------------------------------------------------------

_write_protocol_fixture_wrappers = _bind_child(_protocol_fixture_wiring._write_protocol_fixture_wrappers, _OWNER)
_run_ac3_shared_change_flow_ab_evolution_matrix = _bind_child(_flow_evolution_suite._run_ac3_shared_change_flow_ab_evolution_matrix, _OWNER)


# ---------------------------------------------------------------------------
# AC-4: Multi-Flow Shared Test Reuse, Isolation, Cross-Snapshot & Fake-Evidence Rejections
# ---------------------------------------------------------------------------

_run_ac4_shared_evidence_and_authenticity_matrix = _bind_child(_authenticity_suite._run_ac4_shared_evidence_and_authenticity_matrix, _OWNER)


# ---------------------------------------------------------------------------
# AC-5: Page / Knowledge / Observability Parity, Epoch/Reopen, Zero Pointer Mutation & Non-Offsetting Metrics
# ---------------------------------------------------------------------------

_run_ac5_page_knowledge_observability_parity_matrix = _bind_child(_read_model_parity_suite._run_ac5_page_knowledge_observability_parity_matrix, _OWNER)


# ---------------------------------------------------------------------------
# Report path validation & atomic write (no overwrite, no reparse, non-reserved logs/**)
# ---------------------------------------------------------------------------

E2E_EXTRA_RESERVED_REPORT_PREFIXES: tuple[str, ...] = (
    "logs/ci/b-route-chapter6-leases",
    "logs/ci/b-route-chapter6-gate",
    "logs/ci/b-route-adoption-reviews",
    "logs/ci/b-route-compensation-segments",
)

_E2E_DATED_RESERVED_NAMES: frozenset[str] = frozenset({
    "b-route-candidate-check",
    "b-route-chapter6-leases",
    "b-route-chapter6-gate",
    "b-route-adoption-reviews",
    "b-route-compensation-segments",
})

_E2E_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_is_e2e_extra_reserved_path = _bind_child(_report_path_and_worker_routing._is_e2e_extra_reserved_path, _OWNER)


def validate_e2e_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Pre-validate --report path: non-reserved logs/**/*.json, no reparse, no overwrite."""
    return _report_path_and_worker_routing.validate_e2e_report_path(_OWNER, root, report_rel)


def write_e2e_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically create a new JSON report under non-reserved logs/**/*.json without overwrite."""
    return _report_path_and_worker_routing.write_e2e_report(_OWNER, root, report_rel, payload)
_dispatch_parallel_worker = _bind_child(_report_path_and_worker_routing._dispatch_parallel_worker, _OWNER)


# ---------------------------------------------------------------------------
# Public Entrypoint (AC-1..AC-6 + Epic 5 Handoff Readiness Report)
# ---------------------------------------------------------------------------

def run_b_route_e2e_fault_matrix(
    root: Path | str,
    *,
    include_fault_harness: bool = True,
) -> dict[str, Any]:
    """Run the Story 4.10 read-only E2E Windows fault & shared-change matrix + Epic 5 handoff."""
    return _public_fault_matrix.run_b_route_e2e_fault_matrix(
        _OWNER, root, include_fault_harness=include_fault_harness,
    )


def _resolve_matrix_task_origin(*args, **kwargs):
    return task_resolver.resolve_task_origin(*args, **kwargs)


def _resolve_matrix_input_set(*args, **kwargs):
    return input_set_mod.resolve_input_set(*args, **kwargs)


def _evaluate_matrix_completion_verdict(*args, **kwargs):
    return completion_verdict.evaluate_completion_verdict(*args, **kwargs)
