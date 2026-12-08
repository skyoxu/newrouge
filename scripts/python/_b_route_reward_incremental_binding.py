#!/usr/bin/env python3
"""Read-only Story 5.3 Reward incremental Task & Stage-4/5 binding verifier.

Verifies all five Story 5.3 acceptance criteria against formally published
B-route records, Taskmaster triplet, cumulative MVG baselines, M1 BCL-only
contracts, standalone Reward.tscn protected human zones, Stage-4/Stage-5
semantics, Chapter 5 readiness, Chapter 6 gate, and isolated replay/recovery/
anti-bypass probes without modifying any repository file.
"""
from __future__ import annotations

import atexit
import base64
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
import xml.etree.ElementTree as ET

import _b_route_chapter4_binding as ch4_binding
import _b_route_codec as codec
import _b_route_reward_incremental_binding_binding_cli_and_pointers as _binding_cli_and_pointers
import _b_route_reward_incremental_binding_binding_safe_paths_and_diagnostics as _binding_safe_paths_and_diagnostics
import _b_route_reward_incremental_binding_formal_binding_records as _formal_binding_records
import _b_route_reward_incremental_binding_incremental_binding as _incremental_binding
import _b_route_reward_incremental_binding_legacy_preservation as _legacy_preservation
import _b_route_reward_incremental_binding_offline_fixture_initialization as _offline_fixture_initialization
import _b_route_reward_incremental_binding_offline_recovery_probes as _offline_recovery_probes
import _b_route_reward_incremental_binding_stage4_core_contracts as _stage4_core_contracts
import _b_route_reward_incremental_binding_stage5_clone_fixture as _stage5_clone_fixture
import _b_route_reward_incremental_binding_stage5_decisions as _stage5_decisions
import _b_route_reward_incremental_binding_stage5_readiness_gate as _stage5_readiness_gate
import _b_route_reward_incremental_binding_stage5_receipt_chain as _stage5_receipt_chain
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_commit as commit
import _b_route_commit_projection as commit_projection
import _b_route_consumer_alignment as alignment
import _b_route_input_set as input_set
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_records as records
import _b_route_stage5_obligations as s5_obligations
import _b_route_task_resolver as task_resolver
import account_b_route_sources as sources_cli
import check_b_route_chapter6_gate as ch6_gate_cli
import compile_b_route_tasks as comp_cli
import preview_b_route_task_changes as prev_cli
import reconcile_b_route_chapter5_readiness as ch5_readiness_cli
import validate_overlay_execution as overlay_exec

SCHEMA_VERSION = "newrouge.b-route-reward-incremental-binding.v1"
STORY_KEY_ID = "5-3-以存量增量路径承接真实任务和实施绑定"

DEFAULT_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
DEFAULT_ADOPTION_OPERATION_ID = "OP-reward-52-adopt-20261126"
DEFAULT_3C_OPERATION_ID = "OP-reward-53-3c-20261128"
DEFAULT_CH4_OPERATION_ID = "OP-reward-53-ch4-20261128"
DEFAULT_STAGE5_OPERATION_ID = "OP-reward-53-s5-20261128"

EXPECTED_FLOW_ID = "FLOW-52ab5bfcaf7946d99fa3b303b262a8a8"
EXPECTED_LOGICAL_FLOW_KEY = "combat-reward-return"
EXPECTED_SCENE_PATH = "Game.Godot/Scenes/Reward.tscn"
INCREMENTAL_GDD_PATH = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
OVERLAY_CONTRACTS_PATH = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md"
OVERLAY_SLICE_PATH = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Feature-Slice-M1-Warrior.md"
CORE_CSPROJ_PATH = "Game.Core/Game.Core.csproj"

CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
POLICY_PATH = "docs/planning/b-route/policy.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
REWARD_SCOPE_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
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

EXPECTED_PRODUCER_TASK_ID = 134
EXPECTED_CONSUMER_TASK_ID = 135
ALLOWED_GOVERNED_STATUSES = frozenset({"pending", "in-progress", "review", "done"})
REQUIRED_NON_TASK_SINKS = (
    "governance:b-route-reward-scope-verify",
    "manual:reward-visual-and-feel-signoff",
)
REQUIRED_COMMAND_IDS = (
    "reward-enter-and-lock-offers",
    "reward-confirm-command",
    "reward-skip-command",
    "reward-route-return-command",
    "reward-continue-load-validation-command",
)
REQUIRED_STATE_IDS = (
    "reward-offer-lock-state",
    "reward-presentation-snapshot-state",
    "reward-persistence-and-route-state",
)
REQUIRED_HUMAN_ZONES = ("animation", "art", "layout")
REQUIRED_MVG_TEST_IDS = (
    "combat-core",
    "combat-scene",
    "reward-core",
    "reward-input",
    "reward-idempotency",
    "reward-route",
)

KNOWLEDGE_POINTER_CANDIDATES = (
    "knowledge/current",
    "knowledge/last-known-good",
    "knowledge/latest.json",
)

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_FAKE_ID_RE = re.compile(
    r"(?:for[-_]?test\b|\bfake[-_a-z0-9]+|\bmock[-_a-z0-9]+)",
    re.IGNORECASE,
)
_GODOT_USING_RE = re.compile(r"^\s*using\s+(?:static\s+)?Godot(?:\b|\.)", re.MULTILINE)
_PREMATURE_WITNESS_MARKERS = (
    "fake_witness_task",
    "witness_task",
    "reward-scope-witness",
)

INVARIANTS: dict[str, bool] = {
    "runtime_verified": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}

_CACHED_AC5_PROBE_TEMPLATE: tuple[Any, Path, dict[str, bytes], dict[str, Any]] | None = None


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _binding_safe_paths_and_diagnostics._diag(
        _OWNER, code, stage, entity_id, expected, actual, resume_ref,
    )
_classify_read_exc = _bind_child(_binding_safe_paths_and_diagnostics._classify_read_exc, _OWNER)


def validate_id_arg(value: Any, name: str) -> str:
    return _binding_safe_paths_and_diagnostics.validate_id_arg(_OWNER, value, name)


def _safe_path(root: Path, rel: str, *, allow_logs: bool = False) -> Path:
    return _binding_safe_paths_and_diagnostics._safe_path(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    return _binding_safe_paths_and_diagnostics._safe_read_bytes(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_read_json(
    root: Path,
    rel: str,
    diagnostics: list[dict[str, Any]],
    *,
    allow_logs: bool = False,
    optional: bool = False,
) -> tuple[Any, str | None, bytes | None]:
    return _binding_safe_paths_and_diagnostics._safe_read_json(
        _OWNER, root, rel, diagnostics, allow_logs=allow_logs, optional=optional,
    )
_encode_json_bytes = _bind_child(_binding_safe_paths_and_diagnostics._encode_json_bytes, _OWNER)
_write_temp_file = _bind_child(_binding_safe_paths_and_diagnostics._write_temp_file, _OWNER)
_invoke_cli_json = _bind_child(_binding_cli_and_pointers._invoke_cli_json, _OWNER)
_snapshot_knowledge_pointers = _bind_child(_binding_cli_and_pointers._snapshot_knowledge_pointers, _OWNER)


# ---------------------------------------------------------------------------
# AC-1: Legacy 133 Preservation, Cumulative MVG Retention & Real-Gap B Tasks
# ---------------------------------------------------------------------------

_verify_ac1_incremental_gap_and_legacy_preservation = _bind_child(_legacy_preservation._verify_ac1_incremental_gap_and_legacy_preservation, _OWNER)


# ---------------------------------------------------------------------------
# AC-2: Shared Publication, Flow/Requirement Keys & Dual-Path Lineage
# ---------------------------------------------------------------------------

def _verify_ac2_dual_lineage_and_shared_publication(
    root: Path,
    plan_id: str,
    adoption_op_id: str,
    compile_op_id: str,
    ch4_op_id: str,
    s5_op_id: str,
    diagnostics: list[dict[str, Any]],
    *,
    iset_by_tid: dict[int, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    return _formal_binding_records._verify_ac2_dual_lineage_and_shared_publication(
        _OWNER, root, plan_id, adoption_op_id, compile_op_id, ch4_op_id, s5_op_id, diagnostics,
        iset_by_tid=iset_by_tid,
    )


# ---------------------------------------------------------------------------
# AC-3: Stage-4 Production Boundary, M1 BCL-Only Reuse & Protected Human Zones
# ---------------------------------------------------------------------------

_verify_ac3_stage4_production_boundary_and_bcl_reuse = _bind_child(_stage4_core_contracts._verify_ac3_stage4_production_boundary_and_bcl_reuse, _OWNER)


# ---------------------------------------------------------------------------
# AC-4: Stage-5 Semantics, Chapter 5 Readiness, Chapter 6 Gate & Negative Probes
# ---------------------------------------------------------------------------

_SKIP_DIR_NAMES = frozenset({"bin", "obj", "__pycache__", ".godot", ".import"})
_SKIP_FILE_SUFFIXES = frozenset({".uid", ".import", ".pyc"})


def _iter_safe_rel_files(
    root: Path,
    rel_dir: str,
    *,
    suffix: str | None = None,
    prefix: str | None = None,
    recursive: bool = True,
) -> list[str]:
    """Walk a bounded relative directory with ancestor + entry no_reparse checks."""
    return _stage5_clone_fixture._iter_safe_rel_files(
        _OWNER, root, rel_dir, suffix=suffix, prefix=prefix, recursive=recursive,
    )
_norm_rel = _bind_child(_stage5_clone_fixture._norm_rel, _OWNER)
_collect_nested_ref_paths = _bind_child(_stage5_clone_fixture._collect_nested_ref_paths, _OWNER)
_seed_clean_stage5_workspace = _bind_child(_stage5_clone_fixture._seed_clean_stage5_workspace, _OWNER)
_collect_log_refs_in_formal_doc = _bind_child(_stage5_receipt_chain._collect_log_refs_in_formal_doc, _OWNER)
_compact_receipt_chain_in_workspace = _bind_child(_stage5_receipt_chain._compact_receipt_chain_in_workspace, _OWNER)


_CACHED_AC4_PROBE_OUT: dict[str, tuple[dict[str, Any], bool]] = {}
_CACHED_AC5_PROBE_OUT: dict[str, Any] | None = None


def _build_ch5_decisions_for_task(
    root: Path,
    tid: int,
    plan_id: str,
    *,
    active_stage5_binding_path: str | None = None,
) -> dict[str, Any]:
    return _stage5_decisions._build_ch5_decisions_for_task(
        _OWNER, root, tid, plan_id, active_stage5_binding_path=active_stage5_binding_path,
    )


def _verify_ac4_stage5_readiness_and_chapter6_gate(
    root: Path,
    plan_id: str,
    plan_doc: dict[str, Any] | None,
    active_binding_doc: dict[str, Any] | None,
    master_by_id: dict[int, dict[str, Any]],
    manifests_by_path: dict[str, dict[str, Any]],
    include_contract_probes: bool,
    diagnostics: list[dict[str, Any]],
    *,
    active_stage5_binding_path: str | None = None,
    iset_by_tid: dict[int, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], bool]:
    return _stage5_readiness_gate._verify_ac4_stage5_readiness_and_chapter6_gate(
        _OWNER, root, plan_id, plan_doc, active_binding_doc, master_by_id, manifests_by_path,
        include_contract_probes, diagnostics, active_stage5_binding_path=active_stage5_binding_path,
        iset_by_tid=iset_by_tid,
    )


# ---------------------------------------------------------------------------
# AC-5: Idempotent Replay Preserving Live Status, Pre-Image Recovery & Anti-Bypass
# ---------------------------------------------------------------------------

from _b_route_reward_incremental_binding_offline_runner_source import (_EMBEDDED_OFFLINE_RUNNER)
_get_cached_ac5_probe_workspace = _bind_child(_offline_fixture_initialization._get_cached_ac5_probe_workspace, _OWNER)
_raw_ref_on = _bind_child(_offline_recovery_probes._raw_ref_on, _OWNER)
_verify_ac5_replay_recovery_and_ungoverned_edit_block = _bind_child(_offline_recovery_probes._verify_ac5_replay_recovery_and_ungoverned_edit_block, _OWNER)


# ---------------------------------------------------------------------------
# Public Entrypoints & Exclusive Report Helpers
# ---------------------------------------------------------------------------

def validate_binding_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _incremental_binding.validate_binding_report_path(_OWNER, root, report_rel)


def write_binding_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _incremental_binding.write_binding_report(_OWNER, root, report_rel, payload)


def verify_reward_incremental_binding(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    adoption_operation_id: str = DEFAULT_ADOPTION_OPERATION_ID,
    compile_operation_id: str = DEFAULT_3C_OPERATION_ID,
    chapter4_operation_id: str = DEFAULT_CH4_OPERATION_ID,
    stage5_operation_id: str = DEFAULT_STAGE5_OPERATION_ID,
    include_contract_probes: bool = True,
) -> dict[str, Any]:
    """Execute read-only Story 5.3 verification covering AC-1 through AC-5."""
    return _incremental_binding.verify_reward_incremental_binding(
        _OWNER, root, plan_id=plan_id, adoption_operation_id=adoption_operation_id,
        compile_operation_id=compile_operation_id, chapter4_operation_id=chapter4_operation_id,
        stage5_operation_id=stage5_operation_id, include_contract_probes=include_contract_probes,
    )
