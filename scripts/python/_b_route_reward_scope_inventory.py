"""Read-only Story 5.1 Reward scope, reuse, and pre-Task boundary inventory.

Pins the real production gap on ``combat-reward-return`` before Task-free 3A/3B
planning begins:
- AC-1: Captures live Git identity and canonical raw/normalized digests across
  cumulative source-set, Taskmaster triplet, MVG manifests, M1 overlays,
  Game.Core Reward/Offer contracts & services, and Game.Godot Reward scene/scripts.
  Fixes [61, 83, 84, 85, 114, 115, 128] strictly as ``inspection_reference_only``.
- AC-2: Locates ``ResolveRewardForTest`` and ``GetRewardOfferSnapshotForScene``
  production coupling lines in ``RewardScene.gd`` and ``Main.gd`` and records
  the controlled command / read-only state / thin C# adapter replacement boundary
  without declaring the Flow failed by naming alone or pre-freezing future API/node names.
- AC-3: Enforces ``combat-reward-return`` scope guardrails and rejects Combat/Map
  full refactoring, whole-repo GDScript migration, gameplay/art redesign, or a
  second synonymous Reward Flow.
- AC-4: Proves zero dedicated implementation Task and zero Chapter 5 readiness
  exist yet for ``GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md`` while preserving
  all 133 existing master tasks (127 done, 6 cancelled) untouched.
- AC-5: Audits existing BCL-only Reward/Offer contracts and M1 Overlay reuse
  priority, rejecting gratuitous DTO/event creation and supporting deterministic
  verification against ``docs/planning/b-route/reward-scope-baseline.v1.json``.

Strictly read-only on repository sources, Taskmaster triplet, gameplay code,
and publication pointers. Uses ``_b_route_codec.strict_json_loads`` exclusively.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

import _b_route_codec as codec
import _b_route_reward_scope_inventory_scope_adoption_context as _scope_adoption_context
import _b_route_reward_scope_inventory_scope_baseline_and_report_paths as _scope_baseline_and_report_paths
import _b_route_reward_scope_inventory_scope_contract_reuse as _scope_contract_reuse
import _b_route_reward_scope_inventory_scope_external_proposal as _scope_external_proposal
import _b_route_reward_scope_inventory_scope_guardrails as _scope_guardrails
import _b_route_reward_scope_inventory_scope_inventory as _scope_inventory
import _b_route_reward_scope_inventory_scope_pre_task_proof as _scope_pre_task_proof
import _b_route_reward_scope_inventory_scope_readiness_scan as _scope_readiness_scan
import _b_route_reward_scope_inventory_scope_replacement_boundary as _scope_replacement_boundary
import _b_route_reward_scope_inventory_scope_reuse_gap_map as _scope_reuse_gap_map
import _b_route_reward_scope_inventory_scope_shared_inputs as _scope_shared_inputs
import _b_route_reward_scope_inventory_scope_source_hits_and_audit as _scope_source_hits_and_audit
import _b_route_reward_scope_inventory_scope_task_readers as _scope_task_readers
import _b_route_reward_scope_inventory_scope_tracked_files_and_git as _scope_tracked_files_and_git
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability


SCHEMA_VERSION = "newrouge.b-route-reward-scope-baseline.v1"
STORY_KEY_ID = "5-1-lock-reward-real-change-and-legacy-reuse-boundary"
DEFAULT_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"

TARGET_FLOW_ID = "combat-reward-return"
STANDALONE_REWARD_SCENE = "Game.Godot/Scenes/Reward.tscn"
INCREMENTAL_SOURCE_PATH = "docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md"
TASK_BASELINE_SOURCE_PATH = "docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md"
SOURCE_SET_PATH = "docs/workflows/chapter3-source-set.json"
CATALOG_PATH = "docs/planning/b-route/catalog.v1.json"
ORIGINS_PATH = "docs/planning/b-route/task-origins.v1.json"
ADOPTION_RECEIPT_PATH = "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json"
EXPECTED_ADOPTION_OPERATION_ID = "OP-reward-52-adopt-20261126"
EXPECTED_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
POST_ADOPTION_EVOLVABLE_PREFIXES: tuple[str, ...] = (
    ".taskmaster/tasks/",
    "Game.Core/",
    "Game.Godot/",
)

INSPECTION_REFERENCE_TASK_IDS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
INSPECTION_REFERENCE_BACK_TASK_IDS: tuple[int, ...] = (83, 84, 85, 114, 115, 128)
INSPECTION_REFERENCE_GAMEPLAY_TASK_IDS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
EXPECTED_EXISTING_MASTER_COUNT = 133
EXPECTED_EXISTING_BACK_COUNT = 89
EXPECTED_EXISTING_GAMEPLAY_COUNT = 124
EXPECTED_EXISTING_MASTER_STATUSES: dict[str, int] = {"done": 127, "cancelled": 6}
EXPECTED_REWARD_TEST_IDS: tuple[str, ...] = (
    "reward-core",
    "reward-input",
    "reward-idempotency",
    "reward-route",
)
OUT_OF_SCOPE_EXPANSIONS_REJECTED: tuple[str, ...] = (
    "combat_or_map_full_refactor",
    "whole_repo_gdscript_migration",
    "gameplay_or_balance_or_art_redesign",
    "second_synonymous_reward_flow",
)

REUSABLE_CONTRACT_PATHS: tuple[str, ...] = (
    "Game.Core/Contracts/Offers/OfferItem.cs",
    "Game.Core/Contracts/Offers/OfferLockSnapshot.cs",
    "Game.Core/Contracts/Offers/OfferProvenance.cs",
    "Game.Core/Contracts/Offers/OfferSourceType.cs",
    "Game.Core/Contracts/Interfaces/IOfferService.cs",
    "Game.Core/Contracts/Events/RewardOfferLockedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferPresentedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSelectedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSkippedEvent.cs",
)

CORE_REWARD_SERVICE_PATHS: tuple[str, ...] = (
    "Game.Core/Services/DeterministicOfferService.cs",
    "Game.Core/Services/RewardRouteOwnershipService.cs",
    "Game.Core/Services/OfferPreviewService.cs",
    "Game.Core/Services/RewardEntryModifierPipeline.cs",
)

GODOT_REWARD_PATHS: tuple[str, ...] = (
    "Game.Godot/Scenes/Reward.tscn",
    "Game.Godot/Scripts/RewardScene.gd",
    "Game.Godot/Scripts/Main.gd",
    "Game.Godot/Scripts/Reward/RewardOfferProvider.cs",
    "Game.Godot/Scripts/Reward/RewardEntryModifierPipelineBridge.cs",
)

SAVE_BOUNDARY_PATHS: tuple[str, ...] = (
    "Game.Core/Contracts/Save/AutosaveSnapshot.cs",
    "Game.Core/Contracts/Save/ContinueMetadata.cs",
)

OVERLAY_PATHS: tuple[str, ...] = (
    "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md",
    "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Feature-Slice-M1-Warrior.md",
)

MVG_MANIFEST_PATHS: tuple[str, ...] = (
    "docs/testing/mvg/m1-critical.json",
    "docs/testing/mvg/m1-full.json",
    "docs/testing/mvg/reward-pilot.json",
)

TRIPLET_PATHS: tuple[str, ...] = (
    ".taskmaster/tasks/tasks.json",
    ".taskmaster/tasks/tasks_back.json",
    ".taskmaster/tasks/tasks_gameplay.json",
)

TRACKED_INVENTORY_FILES: tuple[str, ...] = (
    SOURCE_SET_PATH,
    INCREMENTAL_SOURCE_PATH,
    TASK_BASELINE_SOURCE_PATH,
    *TRIPLET_PATHS,
    *MVG_MANIFEST_PATHS,
    *OVERLAY_PATHS,
    *REUSABLE_CONTRACT_PATHS,
    *CORE_REWARD_SERVICE_PATHS,
    *GODOT_REWARD_PATHS,
    *SAVE_BOUNDARY_PATHS,
)

INVARIANTS: dict[str, bool] = {
    "read_only": True,
    "taskmaster_mutated": False,
    "chapter5_readiness_created": False,
    "gameplay_code_mutated": False,
    "runtime_verified": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "implicit_global_refresh_performed": False,
}

_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_GODOT_USAGE_RE = re.compile(r"(?m)^\s*using\s+Godot\b|\bGodot\.")
_PREFREEZE_PROPOSAL_KEYS: tuple[str, ...] = (
    "frozen_future_api_names",
    "frozen_future_class_names",
    "frozen_future_method_names",
    "frozen_future_node_paths",
)
_CHANGE_DELTA_MARKERS: tuple[str, ...] = (
    "gdd-newrouge-reward-production-adapter-v1",
    "reward-production-adapter",
    "reward_production_adapter",
    "fake_witness_task",
    "witness_task",
    "reward-scope-witness",
)


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _scope_shared_inputs._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    """Read a repository-relative file via safe_input + ancestor no_reparse + lexists."""
    return _scope_shared_inputs._safe_read_bytes(_OWNER, root, rel, allow_logs=allow_logs)
_classify_read_exc = _bind_child(_scope_shared_inputs._classify_read_exc, _OWNER)


def validate_rel_arg(value: Any, arg_name: str) -> str:
    """Validate an unpadded nonempty repository-relative path argument and strip leading './'."""
    return _scope_shared_inputs.validate_rel_arg(_OWNER, value, arg_name)
_normalized_digest = _bind_child(_scope_shared_inputs._normalized_digest, _OWNER)
_read_tracked_files = _bind_child(_scope_tracked_files_and_git._read_tracked_files, _OWNER)
_capture_live_git_identity = _bind_child(_scope_tracked_files_and_git._capture_live_git_identity, _OWNER)
_find_line_hits = _bind_child(_scope_source_hits_and_audit._find_line_hits, _OWNER)
_find_ui_for_test_hits = _bind_child(_scope_source_hits_and_audit._find_ui_for_test_hits, _OWNER)
_audit_source_set = _bind_child(_scope_source_hits_and_audit._audit_source_set, _OWNER)
_audit_ac1_reuse_gap_map = _bind_child(_scope_reuse_gap_map._audit_ac1_reuse_gap_map, _OWNER)
_committed_baseline_proves_historical_coupling = _bind_child(_scope_replacement_boundary._committed_baseline_proves_historical_coupling, _OWNER)


def _audit_ac2_replacement_boundary(
    raw_map: dict[str, bytes],
    diagnostics: list[dict[str, Any]],
    *,
    post_adoption_decoupling_allowed: bool = False,
) -> dict[str, Any]:
    return _scope_replacement_boundary._audit_ac2_replacement_boundary(
        _OWNER, raw_map, diagnostics, post_adoption_decoupling_allowed=post_adoption_decoupling_allowed,
    )
_audit_ac3_scope_guardrails = _bind_child(_scope_guardrails._audit_ac3_scope_guardrails, _OWNER)
_extract_master_tasks = _bind_child(_scope_task_readers._extract_master_tasks, _OWNER)
_extract_view_by_tid = _bind_child(_scope_task_readers._extract_view_by_tid, _OWNER)
_text_mentions_change_delta = _bind_child(_scope_task_readers._text_mentions_change_delta, _OWNER)
_collect_json_files_two_level = _bind_child(_scope_task_readers._collect_json_files_two_level, _OWNER)
_detect_post_adoption_context = _bind_child(_scope_adoption_context._detect_post_adoption_context, _OWNER)
_is_governed_post_adoption_readiness_or_binding = _bind_child(_scope_adoption_context._is_governed_post_adoption_readiness_or_binding, _OWNER)


def _scan_bounded_readiness_files(
    root: Path,
    diagnostics: list[dict[str, Any]],
    *,
    post_adoption_ctx: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Bounded scan of Chapter 5 readiness/reconciliation and B-route bindings (never 3B plans)."""
    return _scope_readiness_scan._scan_bounded_readiness_files(
        _OWNER, root, diagnostics, post_adoption_ctx=post_adoption_ctx,
    )
_scan_adopted_3b_plans = _bind_child(_scope_readiness_scan._scan_adopted_3b_plans, _OWNER)


def _audit_ac4_pre_task_proof(
    root: Path,
    parsed_json: dict[str, Any],
    diagnostics: list[dict[str, Any]],
    *,
    post_adoption_ctx: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return _scope_pre_task_proof._audit_ac4_pre_task_proof(
        _OWNER, root, parsed_json, diagnostics, post_adoption_ctx=post_adoption_ctx,
    )
_audit_ac5_contract_reuse = _bind_child(_scope_contract_reuse._audit_ac5_contract_reuse, _OWNER)


def validate_external_proposal(
    proposal: dict[str, Any],
    diagnostics: list[dict[str, Any]],
) -> None:
    """Validate an optional external scope proposal against AC-1..AC-5 redlines."""
    return _scope_external_proposal.validate_external_proposal(_OWNER, proposal, diagnostics)


def build_committed_baseline(inventory_payload: dict[str, Any]) -> dict[str, Any]:
    """Extract the minimal EOL-invariant versioned governance baseline (no volatile fields)."""
    return _scope_baseline_and_report_paths.build_committed_baseline(_OWNER, inventory_payload)


def validate_scope_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _scope_baseline_and_report_paths.validate_scope_report_path(_OWNER, root, report_rel)


def write_scope_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _scope_baseline_and_report_paths.write_scope_report(_OWNER, root, report_rel, payload)


def run_reward_scope_inventory(
    root: Path | str,
    *,
    verify_committed: bool = False,
    baseline_rel: str = DEFAULT_BASELINE_PATH,
    proposal: dict[str, Any] | None = None,
    proposal_rel: str | None = None,
) -> dict[str, Any]:
    """Execute read-only Story 5.1 Reward scope, reuse, and pre-Task boundary inventory."""
    return _scope_inventory.run_reward_scope_inventory(
        _OWNER, root, verify_committed=verify_committed, baseline_rel=baseline_rel, proposal=proposal,
        proposal_rel=proposal_rel,
    )
