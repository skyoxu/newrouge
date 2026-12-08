#!/usr/bin/env python3
"""Read-only Story 5.2 Reward pre-Task formal adoption verifier.

Verifies all six Story 5.2 acceptance criteria against the formally published
B-route records, cumulative source sets, MVG baselines, Taskmaster triplet,
CLI/Planning Page/Knowledge Projection/Observability surfaces, and isolated
Stage-3B contract & replay/drift probes without modifying any repository file.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

import _b_route_adoption as adoption_svc
import _b_route_codec as codec
import _b_route_reward_no_task_adoption_adoption_diagnostics_and_paths as _adoption_diagnostics_and_paths
import _b_route_reward_no_task_adoption_adoption_probes_and_receipts as _adoption_probes_and_receipts
import _b_route_reward_no_task_adoption_adoption_report as _adoption_report
import _b_route_reward_no_task_adoption_consumer_parity as _consumer_parity
import _b_route_reward_no_task_adoption_formal_publication_record as _formal_publication_record
import _b_route_reward_no_task_adoption_log_references_and_clone_seed as _log_references_and_clone_seed
import _b_route_reward_no_task_adoption_native_plan_semantics as _native_plan_semantics
import _b_route_reward_no_task_adoption_observability_probe as _observability_probe
import _b_route_reward_no_task_adoption_prior_task_and_readiness as _prior_task_and_readiness
import _b_route_reward_no_task_adoption_replay_read_only as _replay_read_only
import _b_route_reward_no_task_adoption_source_accounting as _source_accounting
import _b_route_reward_no_task_adoption_stage3b_closed_paths as _stage3b_closed_paths
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_knowledge_projection as projection
import _b_route_observability as observability
import _b_route_planning_input as planning_input
import _b_route_planning_page as planning_page
import _b_route_records as records
import _b_route_source_audit as source_audit
import _b_route_sources as route_sources
import b_route_adoption as adoption_cli
import build_source_ledger

SCHEMA_VERSION = "newrouge.b-route-reward-no-task-adoption.v1"
STORY_KEY_ID = "5-2-formally-adopt-reward-plan-without-change-tasks"

DEFAULT_OPERATION_ID = "OP-reward-52-adopt-20261126"
DEFAULT_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
EXPECTED_FLOW_ID = "FLOW-52ab5bfcaf7946d99fa3b303b262a8a8"
EXPECTED_LOGICAL_FLOW_KEY = "combat-reward-return"
EXPECTED_SCENE_PATH = "Game.Godot/Scenes/Reward.tscn"
EXPECTED_SOURCE_MANIFEST_DIGEST = (
    "sha256:42831406a9d1d060ef00e1e17264da8e3fd9bc8c564cdc7ca89b71865b4732e8"
)
EXPECTED_INPUT_IDENTITY_3B = (
    "sha256:760b00ef46e1011d7c8b05141eea2c84ad5a1d1047d16491a7b3738624ffa83d"
)

CUMULATIVE_SOURCE_SET_PATH = "docs/workflows/chapter3-source-set.json"
REWARD_SOURCE_SET_PATH = "docs/workflows/b-route-reward-source-set.json"
BASELINE_GDD_PATH = "docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md"
INCREMENTAL_GDD_PATH = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
REWARD_SCOPE_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
EXPECTED_RETIREMENTS = (
    "_bmad-output/gdd.md",
    "docs/gdd/GDD-NEWROUGE-V1.md",
    "docs/gdd/ui-gdd-flow.md",
)

CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
TASKS_MASTER_PATH = ".taskmaster/tasks/tasks.json"
TASKS_BACK_PATH = ".taskmaster/tasks/tasks_back.json"
TASKS_GAMEPLAY_PATH = ".taskmaster/tasks/tasks_gameplay.json"
MVG_CRITICAL_PATH = "docs/testing/mvg/m1-critical.json"
MVG_FULL_PATH = "docs/testing/mvg/m1-full.json"
MVG_PILOT_PATH = "docs/testing/mvg/reward-pilot.json"

LEGACY_REWARD_TASK_IDS = (61, 83, 84, 85, 114, 115, 128)
LEGACY_MASTER_TASK_COUNT = 133
LEGACY_BACK_TASK_COUNT = 89
LEGACY_GAMEPLAY_TASK_COUNT = 124
LEGACY_DONE_COUNT = 127
LEGACY_CANCELLED_COUNT = 6

RETAINED_3A_ACCOUNT_REPORT = (
    "logs/ci/2026-11-26/b-route-sources/reward-52-src-r5/account-03/account/report.json"
)
RETAINED_3A_AUDIT_REPORT = (
    "logs/ci/2026-11-26/b-route-source-audit/reward-52-audit-r10/audit-01/report.json"
)
RETAINED_3A_VERIFY_REPORT = (
    "logs/ci/2026-11-26/b-route-source-audit/reward-52-audit-r10/verify-01/report.json"
)
RETAINED_3B_RUN_ID = "reward-52-mvg-r9"
RETAINED_3A_AUDIT_RUN_ID = "reward-52-audit-r10"
RETAINED_3B_HANDOFF = "logs/ci/mvg-planning/reward-52-mvg-r9/handoff.json"
RETAINED_3B_ADMISSION = "logs/ci/mvg-planning/reward-52-mvg-r9/accepted-chain/admission-review.json"
RETAINED_3B_GLOBAL_AUDITS_DIR = "logs/ci/mvg-planning/reward-52-mvg-r9/global-audits"
RETAINED_3B_CONTRACT = "logs/ci/2026-11-26/story-5-2-online/planning-contract.r8.json"
RETAINED_3B_PREPARED = (
    "logs/ci/2026-11-26/b-route-planning-input/reward-52-mvg-r8/"
    "760b00ef46e1011d7c8b05141eea2c84ad5a1d1047d16491a7b3738624ffa83d/prepared.json"
)
RETAINED_OPS_DIR = "logs/ci/b-route-operations"

REQUIRED_NON_TASK_SINKS = (
    "governance:b-route-reward-scope-verify",
    "manual:reward-visual-and-feel-signoff",
)
REQUIRED_FOUR_PART_KINDS = ("domain_rules", "csharp_adapter", "binding", "scene")
REQUIRED_COMMAND_IDS = (
    "reward-confirm-command",
    "reward-skip-command",
    "reward-route-return-command",
)
REQUIRED_BRANCH_KINDS = ("failure", "cancel", "return")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_REQ_ID_RE = re.compile(r"^RQ-[A-Za-z0-9._-]+$")
_SB_ID_RE = re.compile(r"^SB-[A-Za-z0-9._-]+$")
_FAKE_ID_RE = re.compile(
    r"(?:for[-_]?test\b|\bfake[-_a-z0-9]+|\bmock[-_a-z0-9]+)",
    re.IGNORECASE,
)
_PREMATURE_DELTA_MARKERS = (
    "gdd-newrouge-reward-production-adapter-v1",
    "reward-production-adapter",
    "reward_production_adapter",
    "fake_witness_task",
    "witness_task",
    "reward-scope-witness",
)
_GOVERNED_DOWNSTREAM_FLOW_STATES = frozenset({
    "3b_adopted_awaiting_3c",
    "partial_planning",
    "3c_compiled",
    "stage4_bound",
    "stage5_bound",
})

INVARIANTS: dict[str, bool] = {
    "readiness": False,
    "runtime_verified": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _adoption_diagnostics_and_paths._diag(
        _OWNER, code, stage, entity_id, expected, actual, resume_ref,
    )
_classify_read_exc = _bind_child(_adoption_diagnostics_and_paths._classify_read_exc, _OWNER)


def validate_id_arg(value: Any, name: str) -> str:
    return _adoption_diagnostics_and_paths.validate_id_arg(_OWNER, value, name)


def _safe_path(root: Path, rel: str, *, allow_logs: bool = False) -> Path:
    return _adoption_diagnostics_and_paths._safe_path(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    return _adoption_diagnostics_and_paths._safe_read_bytes(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_read_json(
    root: Path,
    rel: str,
    diagnostics: list[dict[str, Any]],
    *,
    allow_logs: bool = False,
    optional: bool = False,
) -> tuple[Any, str | None, bytes | None]:
    return _adoption_diagnostics_and_paths._safe_read_json(
        _OWNER, root, rel, diagnostics, allow_logs=allow_logs, optional=optional,
    )
_normalized_digest = _bind_child(_adoption_diagnostics_and_paths._normalized_digest, _OWNER)
_run_adoption_cli = _bind_child(_adoption_probes_and_receipts._run_adoption_cli, _OWNER)
_formal_paths_for = _bind_child(_adoption_probes_and_receipts._formal_paths_for, _OWNER)
_snapshot_raw_digests = _bind_child(_adoption_probes_and_receipts._snapshot_raw_digests, _OWNER)
_encode_json_bytes = _bind_child(_adoption_probes_and_receipts._encode_json_bytes, _OWNER)
_write_temp_file = _bind_child(_adoption_probes_and_receipts._write_temp_file, _OWNER)
_contains_key_recursive = _bind_child(_adoption_probes_and_receipts._contains_key_recursive, _OWNER)


def _scan_bounded_json_paths(root: Path, base_rel: str, *, allow_logs: bool = False) -> list[str]:
    return _adoption_probes_and_receipts._scan_bounded_json_paths(
        _OWNER, root, base_rel, allow_logs=allow_logs,
    )
_count_pre_created_task_or_readiness = _bind_child(_prior_task_and_readiness._count_pre_created_task_or_readiness, _OWNER)


# ---------------------------------------------------------------------------
# AC-1: Source Accounting & Independent 3A Audit
# ---------------------------------------------------------------------------

_verify_ac1_source_accounting_and_audit = _bind_child(_source_accounting._verify_ac1_source_accounting_and_audit, _OWNER)


# ---------------------------------------------------------------------------
# AC-2: Native 3B Semantic Planning & Independent Admission
# ---------------------------------------------------------------------------

_scan_definitions_for_fake_interfaces = _bind_child(_native_plan_semantics._scan_definitions_for_fake_interfaces, _OWNER)
_verify_ac2_native_3b_semantic_admission = _bind_child(_native_plan_semantics._verify_ac2_native_3b_semantic_admission, _OWNER)


# ---------------------------------------------------------------------------
# AC-3: Shared Publication, Identity Preservation & Taskmaster Boundary
# ---------------------------------------------------------------------------

_verify_ac3_shared_publication_and_identity = _bind_child(_formal_publication_record._verify_ac3_shared_publication_and_identity, _OWNER)


# ---------------------------------------------------------------------------
# AC-4: Cross-Session Replay, Explicit Replan Lineage & Tamper/Drift Probes
# ---------------------------------------------------------------------------

_collect_log_refs_recursive = _bind_child(_log_references_and_clone_seed._collect_log_refs_recursive, _OWNER)
_seed_isolated_formal_repo = _bind_child(_log_references_and_clone_seed._seed_isolated_formal_repo, _OWNER)


def _verify_ac4_cross_session_replay_replan_and_drift(
    root: Path,
    operation_id: str,
    read_target_op_id: str,
    plan_id: str,
    plan_doc: dict[str, Any] | None,
    commit_doc: dict[str, Any] | None,
    include_contract_probes: bool,
    diagnostics: list[dict[str, Any]],
    *,
    preverified_live_read: tuple[int, bool] | None = None,
) -> dict[str, Any]:
    return _replay_read_only._verify_ac4_cross_session_replay_replan_and_drift(
        _OWNER, root, operation_id, read_target_op_id, plan_id, plan_doc, commit_doc,
        include_contract_probes, diagnostics, preverified_live_read=preverified_live_read,
    )


# ---------------------------------------------------------------------------
# AC-5: CLI / Planning Page / Knowledge Projection / Observability Parity
# ---------------------------------------------------------------------------

_run_isolated_observability_probe = _bind_child(_observability_probe._run_isolated_observability_probe, _OWNER)
_verify_ac5_cli_page_observability_parity = _bind_child(_consumer_parity._verify_ac5_cli_page_observability_parity, _OWNER)


# ---------------------------------------------------------------------------
# AC-6: Stage-3B Required Input Closure & Positive/Negative Gate Matrix
# ---------------------------------------------------------------------------

_verify_ac6_stage_3b_closure_and_gate_matrix = _bind_child(_stage3b_closed_paths._verify_ac6_stage_3b_closure_and_gate_matrix, _OWNER)


# ---------------------------------------------------------------------------
# Public Entrypoints & Exclusive Report Helpers
# ---------------------------------------------------------------------------

def validate_adoption_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _adoption_report.validate_adoption_report_path(_OWNER, root, report_rel)


def write_adoption_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _adoption_report.write_adoption_report(_OWNER, root, report_rel, payload)


def verify_reward_no_task_adoption(
    root: Path | str,
    *,
    operation_id: str = DEFAULT_OPERATION_ID,
    plan_id: str = DEFAULT_PLAN_ID,
    strict_pre_3c: bool = False,
    include_contract_probes: bool = True,
) -> dict[str, Any]:
    """Execute read-only Story 5.2 verification covering AC-1 through AC-6."""
    return _adoption_report.verify_reward_no_task_adoption(
        _OWNER, root, operation_id=operation_id, plan_id=plan_id, strict_pre_3c=strict_pre_3c,
        include_contract_probes=include_contract_probes,
    )
