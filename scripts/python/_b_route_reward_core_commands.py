#!/usr/bin/env python3
"""Read-only Story 5.4 Reward controlled production commands & read-only state verifier.

Verifies all five Story 5.4 acceptance criteria against Task 134 B-route origin,
Stage-4/5 binding semantics, pure C# BCL-only Game.Core services, immutable
ReadOnlyCollection snapshots, M1 contract preservation, xUnit test coverage, and
Story 5.5 handoff boundaries without modifying any repository file.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
from pathlib import Path
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True

import _b_route_chapter4_binding as ch4_binding
import _b_route_codec as codec
import _b_route_reward_core_commands_core_commands_and_snapshot as _core_commands_and_snapshot
import _b_route_reward_core_commands_core_handoff_boundaries as _core_handoff_boundaries
import _b_route_reward_core_commands_core_m1_contract as _core_m1_contract
import _b_route_reward_core_commands_core_origin_assurance as _core_origin_assurance
import _b_route_reward_core_commands_core_read_guards as _core_read_guards
import _b_route_reward_core_commands_core_report_paths as _core_report_paths
import _b_route_reward_core_commands_core_source_walk as _core_source_walk
import _b_route_reward_core_commands_core_tests as _core_tests
import _b_route_reward_core_commands_core_verification as _core_verification
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_task_resolver as task_resolver

SCHEMA_VERSION = "newrouge.b-route-reward-core-commands.v1"
STORY_KEY_ID = "5-4-实现奖励受控生产命令与只读状态边界"

DEFAULT_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
EXPECTED_PRODUCER_TASK_ID = 134
EXPECTED_CONSUMER_TASK_ID = 135
EXPECTED_FLOW_ID = "FLOW-52ab5bfcaf7946d99fa3b303b262a8a8"
EXPECTED_LOGICAL_FLOW_KEY = "combat-reward-return"

CORE_CSPROJ_PATH = "Game.Core/Game.Core.csproj"
REWARD_SCOPE_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
OVERLAY_CONTRACTS_PATH = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md"

REWARD_STATE_OWNER_PATH = "Game.Core/Services/Reward/RewardProductionStateOwner.cs"
REWARD_SNAPSHOT_PATH = "Game.Core/Services/Reward/RewardPresentationSnapshot.cs"
REWARD_COMMAND_SERVICE_PATH = "Game.Core/Services/Reward/RewardProductionCommandService.cs"
REWARD_CORE_TESTS_PATH = "Game.Core.Tests/Services/Reward/RewardProductionCommandServiceTests.cs"

PRESERVED_STABLE_TESTS = (
    "Game.Core.Tests/Services/RewardSelectionServiceTests.cs",
    "Game.Core.Tests/Services/OfferServiceDeterminismTests.cs",
    "Game.Core.Tests/Services/RewardOfferLockingServiceTests.cs",
    "Game.Core.Tests/Integration/MvgRewardOfferIntegrationTests.cs",
)

M1_PRESERVED_CONTRACTS = (
    "Game.Core/Contracts/Offers/OfferItem.cs",
    "Game.Core/Contracts/Offers/OfferLockSnapshot.cs",
    "Game.Core/Contracts/Offers/OfferProvenance.cs",
    "Game.Core/Contracts/Offers/OfferSourceType.cs",
    "Game.Core/Contracts/Interfaces/IOfferService.cs",
    "Game.Core/Contracts/Events/RewardOfferLockedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferPresentedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSelectedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSkippedEvent.cs",
    "Game.Core/Contracts/Save/AutosaveSnapshot.cs",
    "Game.Core/Contracts/Save/ContinueMetadata.cs",
)

EXPECTED_OFFER_CONTRACT_FILES = frozenset({
    "OfferItem.cs",
    "OfferLockSnapshot.cs",
    "OfferProvenance.cs",
    "OfferSourceType.cs",
})

EXPECTED_REWARD_EVENT_CONTRACT_FILES = frozenset({
    "RewardOfferLockedEvent.cs",
    "RewardOfferPresentedEvent.cs",
    "RewardOfferSelectedEvent.cs",
    "RewardOfferSkippedEvent.cs",
})

STORY_55_THIN_ADAPTER_PATH = "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs"

STORY_55_UNTOUCHED_FILES = (
    "Game.Godot/Scenes/Reward.tscn",
    "Game.Godot/Scripts/RewardScene.gd",
    "Game.Godot/Scripts/Main.gd",
)

KNOWLEDGE_POINTER_CANDIDATES = (
    "knowledge/current",
    "knowledge/last-known-good",
    "knowledge/latest.json",
)

REQUIRED_COMMAND_METHODS = (
    "EnterAndLockOffers",
    "GetPresentationSnapshot",
    "PreviewSelectionOrReturn",
    "Confirm",
    "Skip",
    "ResolveRouteReturn",
    "ValidateAndRestoreContinue",
)

REQUIRED_OWNER_READONLY_METHODS = (
    "GetSnapshot",
    "TryGetSnapshot",
    "GetAutosaveHistory",
)

INVARIANTS: dict[str, bool] = {
    "local_command_scope_only": True,
    "runtime_verified": False,
    "flow_completed": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_GODOT_USING_RE = re.compile(r"^\s*using\s+(?:static\s+)?Godot(?:\b|\.)", re.MULTILINE)
_GODOT_SYMBOL_RE = re.compile(r"\bGodot\.")
_PUBLIC_FOR_TEST_RE = re.compile(r"\bpublic\s+[^;{\n]*\b[A-Za-z0-9_]*ForTest\s*\(")
_PUBLIC_CANCEL_RE = re.compile(r"\bpublic\s+[^;{\n]*\bCancel[A-Za-z0-9_]*\s*\(")
_PUBLIC_MUTABLE_PROP_RE = re.compile(
    r"\bpublic\s+(?:Dictionary|List|HashSet|ObservableCollection)<[^>]+>\s+[A-Za-z0-9_]+\s*\{"
)
_PUBLIC_SETTER_RE = re.compile(r"\bpublic\s+[^;{\n]+\{\s*get;\s*(?:public\s+)?set;\s*\}")
_FACT_METHOD_RE = re.compile(
    r"\[Fact\]\s*(?://[^\n]*\n\s*)*public\s+(?:async\s+)?(?:void|Task)\s+([A-Za-z0-9_]+)\s*\("
)
_STRICT_SHOULD_WHEN_RE = re.compile(r"^Should[A-Z][a-zA-Z0-9]*_When[A-Z][a-zA-Z0-9]*$")
_GRATUITOUS_CONTRACT_RE = re.compile(
    r"\b(RewardPresentation|RewardProduction|RewardCommand|RewardContinueValidation)\w*\b"
)
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_THIN_ADAPTER_CLASS_RE = re.compile(r"\bclass\s+RewardSceneThinAdapter\b")


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _core_read_guards._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)
_classify_read_exc = _bind_child(_core_read_guards._classify_read_exc, _OWNER)


def validate_id_arg(value: Any, name: str) -> str:
    return _core_read_guards.validate_id_arg(_OWNER, value, name)


def _safe_path(root: Path, rel: str, *, allow_logs: bool = False) -> Path:
    return _core_read_guards._safe_path(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    return _core_read_guards._safe_read_bytes(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_read_text(root: Path, rel: str, diagnostics: list[dict[str, Any]], *, allow_logs: bool = False) -> str | None:
    return _core_read_guards._safe_read_text(_OWNER, root, rel, diagnostics, allow_logs=allow_logs)


def _safe_read_json(
    root: Path,
    rel: str,
    diagnostics: list[dict[str, Any]],
    *,
    allow_logs: bool = False,
) -> dict[str, Any] | None:
    return _core_read_guards._safe_read_json(_OWNER, root, rel, diagnostics, allow_logs=allow_logs)
_normalized_text_digest = _bind_child(_core_read_guards._normalized_text_digest, _OWNER)
_strip_cs_comments = _bind_child(_core_source_walk._strip_cs_comments, _OWNER)
_walk_cs_files_no_reparse = _bind_child(_core_source_walk._walk_cs_files_no_reparse, _OWNER)
_snapshot_knowledge_pointers = _bind_child(_core_source_walk._snapshot_knowledge_pointers, _OWNER)


# ---------------------------------------------------------------------------
# AC-1: Task 134 Origin, Game.Core BCL Purity, and Stage-4 Type Alignment
# ---------------------------------------------------------------------------

_verify_ac1_origin_bcl_and_stage4_types = _bind_child(_core_origin_assurance._verify_ac1_origin_bcl_and_stage4_types, _OWNER)


# ---------------------------------------------------------------------------
# AC-2: Immutable Read-Only Snapshot & Controlled Production Commands
# ---------------------------------------------------------------------------

_verify_ac2_readonly_state_and_commands = _bind_child(_core_commands_and_snapshot._verify_ac2_readonly_state_and_commands, _OWNER)


# ---------------------------------------------------------------------------
# AC-3: M1 Contract Reuse & Zero Gratuitous DTOs under Game.Core/Contracts
# ---------------------------------------------------------------------------

_verify_ac3_m1_contracts_preserved = _bind_child(_core_m1_contract._verify_ac3_m1_contracts_preserved, _OWNER)


# ---------------------------------------------------------------------------
# AC-4: xUnit Coverage, Strict Naming, Preserved Tests & Optional Dotnet Summary
# ---------------------------------------------------------------------------

_verify_ac4_tests_and_summary = _bind_child(_core_tests._verify_ac4_tests_and_summary, _OWNER)


# ---------------------------------------------------------------------------
# AC-5: Local Handoff Boundaries, Story 5.5 Untouched, Knowledge Unchanged
# ---------------------------------------------------------------------------

_verify_ac5_handoff_boundaries = _bind_child(_core_handoff_boundaries._verify_ac5_handoff_boundaries, _OWNER)


# ---------------------------------------------------------------------------
# Public Entrypoints & Report Helpers
# ---------------------------------------------------------------------------

_validate_logs_input_path = _bind_child(_core_report_paths._validate_logs_input_path, _OWNER)


def validate_core_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _core_report_paths.validate_core_report_path(_OWNER, root, report_rel)


def write_core_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _core_report_paths.write_core_report(_OWNER, root, report_rel, payload)


def verify_reward_core_commands(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    dotnet_summary: str | None = None,
) -> dict[str, Any]:
    """Execute fast read-only Story 5.4 verification covering AC-1 through AC-5."""
    return _core_verification.verify_reward_core_commands(
        _OWNER, root, plan_id=plan_id, dotnet_summary=dotnet_summary,
    )
