"""Read-only Story 5.7 Windows real-input Reward dual-path evidence verifier.

Verifies all seven Story 5.7 acceptance criteria from committed formal B-route
records, docs/planning/b-route/reward-dual-path-evidence.v1.json, tracked
Reward gameplay/scene/contract/test/manifest files, and optional local Windows
VerificationScope and coverage-receipt.json artifacts without mutating any
repository file.
"""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True

import _b_route_codec as codec
import _b_route_reward_dual_path_evidence_dual_ac_matrix as _dual_ac_matrix
import _b_route_reward_dual_path_evidence_dual_diagnostics_and_paths as _dual_diagnostics_and_paths
import _b_route_reward_dual_path_evidence_dual_dimensions as _dual_dimensions
import _b_route_reward_dual_path_evidence_dual_env_and_runtime_receipts as _dual_env_and_runtime_receipts
import _b_route_reward_dual_path_evidence_dual_legacy_publication as _dual_legacy_publication
import _b_route_reward_dual_path_evidence_dual_lineage as _dual_lineage
import _b_route_reward_dual_path_evidence_dual_policy_boundary as _dual_policy_boundary
import _b_route_reward_dual_path_evidence_dual_public_report_paths as _dual_public_report_paths
import _b_route_reward_dual_path_evidence_dual_raw_reports as _dual_raw_reports
import _b_route_reward_dual_path_evidence_dual_tracked_digests as _dual_tracked_digests
import _b_route_reward_dual_path_evidence_dual_verdict_isolation as _dual_verdict_isolation
import _b_route_reward_dual_path_evidence_dual_verdict_truth as _dual_verdict_truth
import _b_route_reward_dual_path_evidence_dual_verification as _dual_verification
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_reward_continue_recovery as reward_continue
import _b_route_reward_core_commands as reward_core
import _b_route_reward_thin_adapter as reward_adapter

SCHEMA_VERSION = "newrouge.b-route-reward-dual-path-verify.v1"
EVIDENCE_SCHEMA_VERSION = "newrouge.b-route-reward-dual-path-evidence.v1"
STORY_KEY_ID = "5-7"

DEFAULT_PLAN_ID = reward_core.DEFAULT_PLAN_ID
EXPECTED_PRODUCER_TASK_ID = reward_core.EXPECTED_PRODUCER_TASK_ID
EXPECTED_CONSUMER_TASK_ID = reward_core.EXPECTED_CONSUMER_TASK_ID
EXPECTED_FLOW_ID = reward_core.EXPECTED_FLOW_ID
EXPECTED_LOGICAL_FLOW_KEY = reward_core.EXPECTED_LOGICAL_FLOW_KEY
EXPECTED_LEGACY_REFERENCE_TASKS: tuple[int, ...] = (61, 83, 84, 85, 114, 115, 128)
EXPECTED_EVIDENCE_PATH = "docs/planning/b-route/reward-dual-path-evidence.v1.json"
MANUAL_SIGNOFF_ID = "manual:reward-visual-and-feel-signoff"
POST_58_SWITCH_COMMIT_REL = "docs/planning/b-route/commits/OP-b-route-default-switch-58.json"

REQUIRED_AC_BR_IDS: tuple[str, ...] = tuple(f"AC-BR-{idx:02d}" for idx in range(1, 24))
MANUAL_PENDING_AC_BR_IDS: frozenset[str] = frozenset({"AC-BR-10", "AC-BR-13", "AC-BR-18", "AC-BR-21"})

REQUIRED_SEVEN_DIMENSIONS: tuple[str, ...] = (
    "preparation_mode",
    "input_mode",
    "production_command_and_observed_outcome",
    "runtime_environment",
    "relevant_inputs_and_snapshot",
    "raw_reports",
    "stability_and_tier_classification",
)

REQUIRED_STABILITY_CLASSES: tuple[str, ...] = (
    "planning_stability",
    "apply_idempotency",
    "reward_business_idempotency",
)

REQUIRED_SIX_EVIDENCE_CLASSES: tuple[str, ...] = (
    "fixture_setup",
    "static_wiring_and_compile",
    "scene_method",
    "engine_action_input",
    "os_mouse_uncovered",
    "human_visual_and_feel_pending",
)

REQUIRED_LINEAGE_COMMITS: tuple[str, ...] = (
    "docs/planning/b-route/commits/OP-reward-52-adopt-20261126.json",
    "docs/planning/b-route/commits/OP-reward-53-3c-20261128.json",
    "docs/planning/b-route/commits/OP-reward-53-ch4-20261128.json",
    "docs/planning/b-route/commits/OP-reward-53-s5-20261128.json",
    "docs/planning/b-route/commits/OP-reward-57-ch4-20261130.json",
    "docs/planning/b-route/commits/OP-reward-57-s5-20261130.json",
)

REQUIRED_BINDING_REVISIONS: tuple[int, ...] = (1, 2, 3, 4, 5)

REQUIRED_TRACKED_SEALED_FILES: tuple[str, ...] = (
    "Game.Core/Services/Reward/RewardProductionStateOwner.cs",
    "Game.Core/Services/Reward/RewardPresentationSnapshot.cs",
    "Game.Core/Services/Reward/RewardProductionCommandService.cs",
    "Game.Godot/Scenes/Reward.tscn",
    "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs",
    "Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs",
    "Game.Godot/Scripts/RewardScene.gd",
    "Game.Godot/Scripts/Main.gd",
    "Game.Godot/Scripts/UI/MainMenu.cs",
    "docs/testing/mvg/m1-critical.json",
    "docs/testing/mvg/m1-full.json",
    "docs/testing/mvg/reward-pilot.json",
    f"docs/planning/b-route/plans/{DEFAULT_PLAN_ID}/1.json",
    f"docs/planning/b-route/bindings/{DEFAULT_PLAN_ID}/5.json",
)

REQUIRED_RECOVERY_LOCATOR_KEYS: tuple[str, ...] = (
    "policy",
    "catalog",
    "task_origins",
    "active_plan",
    "active_stage5_binding",
    "verification_scope",
    "run1_receipt",
    "run2_receipt",
    "chapter7_slice",
    "flow_verdict",
    "observability_report",
)

_TRIVIAL_APPLICABILITY_TOKENS: frozenset[str] = frozenset({
    "n/a",
    "na",
    "none",
    "null",
    "skip",
    "skipped",
    "todo",
    "tbd",
    "waive",
    "waived",
    "pass",
    "ok",
})

_FORBIDDEN_BLANKET_CLAIM_RE = re.compile(
    r"(?:\b302\s+script\s+tests?\b|\b302\s+tests?\b|302项|\bprotocol\s+fixture\s+proves\s+runtime\b|\bfake\s+runner\s+proves\s+runtime\b)",
    re.IGNORECASE,
)

_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

STATIC_INVARIANTS: dict[str, bool] = {
    "protocol_fixture_only": False,
    "windows_os_proves_os_mouse_input": False,
    "manual_pending": True,
    "flow_completed": False,
    "cumulative_full_mvg_completed": False,
    "publish_pointer_mutated": False,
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
    return _dual_diagnostics_and_paths._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)
_is_nonempty_str = _bind_child(_dual_diagnostics_and_paths._is_nonempty_str, _OWNER)
_is_strict_hex64 = _bind_child(_dual_diagnostics_and_paths._is_strict_hex64, _OWNER)
_strip_hash_anchor = _bind_child(_dual_diagnostics_and_paths._strip_hash_anchor, _OWNER)
_check_path_ancestors_no_reparse = _bind_child(_dual_diagnostics_and_paths._check_path_ancestors_no_reparse, _OWNER)
_resolve_optional_log_json = _bind_child(_dual_diagnostics_and_paths._resolve_optional_log_json, _OWNER)


def _normalize_report_path_to_rel(
    root: Path,
    raw_path: Any,
    diagnostics: list[dict[str, Any]],
    entity_id: str,
    *,
    receipt_dir_rel: str | None = None,
) -> str | None:
    return _dual_diagnostics_and_paths._normalize_report_path_to_rel(
        _OWNER, root, raw_path, diagnostics, entity_id, receipt_dir_rel=receipt_dir_rel,
    )
_reverify_xml_or_trx_under_logs = _bind_child(_dual_raw_reports._reverify_xml_or_trx_under_logs, _OWNER)
_inspect_live_policy_and_switch_boundary = _bind_child(_dual_policy_boundary._inspect_live_policy_and_switch_boundary, _OWNER)
_verify_tracked_digests = _bind_child(_dual_tracked_digests._verify_tracked_digests, _OWNER)
_verify_ac1 = _bind_child(_dual_env_and_runtime_receipts._verify_ac1, _OWNER)
_verify_ac2 = _bind_child(_dual_lineage._verify_ac2, _OWNER)
_verify_ac3 = _bind_child(_dual_verdict_truth._verify_ac3, _OWNER)
_verify_ac4 = _bind_child(_dual_verdict_isolation._verify_ac4, _OWNER)
_verify_ac5 = _bind_child(_dual_ac_matrix._verify_ac5, _OWNER)
_verify_ac6 = _bind_child(_dual_legacy_publication._verify_ac6, _OWNER)
_verify_ac7 = _bind_child(_dual_dimensions._verify_ac7, _OWNER)


def validate_dual_path_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _dual_public_report_paths.validate_dual_path_report_path(_OWNER, root, report_rel)


def write_dual_path_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _dual_public_report_paths.write_dual_path_report(_OWNER, root, report_rel, payload)


def verify_reward_dual_path_evidence(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    evidence_path: str = EXPECTED_EVIDENCE_PATH,
    scope_report: str | None = None,
    receipts: tuple[str, ...] | list[str] = (),
) -> dict[str, Any]:
    """Execute fast read-only Story 5.7 verification covering AC-1 through AC-7."""
    return _dual_verification.verify_reward_dual_path_evidence(
        _OWNER, root, plan_id=plan_id, evidence_path=evidence_path, scope_report=scope_report,
        receipts=receipts,
    )
