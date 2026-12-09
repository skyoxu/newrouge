"""Read-only Story 5.5 Reward native scene C# thin adapter verifier service.

Verifies Task 135 (GM-0235) B-route origin, standalone native Reward.tscn
integrity, C# thin adapter & session bridge governance, production GDScript
decoupling from *ForTest and mutable state hooks, static .tscn/adapter wiring,
fail-closed control/lifecycle guards, duplicate-submit protection, GdUnit4
suite integrity, and Story 5.6/5.7 handoff boundaries without mutating any
repository file.
"""
from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import _b_route_chapter7_slice as ch7_slice
import _b_route_codec as codec
import _b_route_reward_thin_adapter_adapter_boundary_invariants as _adapter_boundary_invariants
import _b_route_reward_thin_adapter_adapter_diagnostics_and_comments as _adapter_diagnostics_and_comments
import _b_route_reward_thin_adapter_adapter_gdunit_inputs as _adapter_gdunit_inputs
import _b_route_reward_thin_adapter_adapter_methods_and_scan as _adapter_methods_and_scan
import _b_route_reward_thin_adapter_adapter_report_path as _adapter_report_path
import _b_route_reward_thin_adapter_adapter_source_verification as _adapter_source_verification
import _b_route_reward_thin_adapter_adapter_state_ownership as _adapter_state_ownership
import _b_route_reward_thin_adapter_adapter_test_reverification as _adapter_test_reverification
import _b_route_reward_thin_adapter_adapter_verification as _adapter_verification
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_observability as observability
import _b_route_reward_core_commands as reward_core

SCHEMA_VERSION = "newrouge.b-route-reward-thin-adapter.v1"
STORY_KEY_ID = "5-5"

DEFAULT_PLAN_ID = reward_core.DEFAULT_PLAN_ID
EXPECTED_CONSUMER_TASK_ID = 135
EXPECTED_BUSINESS_ID = "GM-0235"
EXPECTED_FLOW_ID = reward_core.EXPECTED_FLOW_ID
EXPECTED_LOGICAL_FLOW_KEY = reward_core.EXPECTED_LOGICAL_FLOW_KEY

REWARD_SCENE_PATH = "Game.Godot/Scenes/Reward.tscn"
REWARD_SCENE_RAW_DIGEST = "sha256:182d5fd751460f448a120286d2ebba72c187fd00bbdceb03844d1c5cf549f6c0"
THIN_ADAPTER_PATH = "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs"
SESSION_BRIDGE_PATH = "Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs"
REWARD_GD_PATH = "Game.Godot/Scripts/RewardScene.gd"
MAIN_GD_PATH = "Game.Godot/Scripts/Main.gd"
EVENT_TYPES_PATH = "Game.Core/Contracts/EventTypes.cs"

NON_TARGET_SCENES: tuple[str, ...] = (
    "Game.Godot/Scenes/Combat.tscn",
    "Game.Godot/Scenes/Map/Map.tscn",
    "Game.Godot/Scenes/Shop.tscn",
)

NEW_GDUNIT_SUITE_PATH = "Tests.Godot/tests/Scenes/Reward/test_reward_thin_adapter_production_flow.gd"
EXISTING_GDUNIT_SUITES: tuple[str, ...] = (
    "Tests.Godot/tests/Integration/Mvg/test_reward_input_journey.gd",
    "Tests.Godot/tests/Integration/Mvg/test_reward_claim_idempotency.gd",
    "Tests.Godot/tests/Scenes/Reward/test_reward_scene_route_roundtrip.gd",
)

REQUIRED_GDUNIT_SUITE_NAMES: tuple[str, ...] = (
    "test_reward_thin_adapter_production_flow",
    "test_reward_scene_route_roundtrip",
    "test_reward_input_journey",
    "test_reward_claim_idempotency",
)

REQUIRED_ADAPTER_METHODS: tuple[str, ...] = (
    "OnSelectCandidate",
    "OnConfirmPressed",
    "OnSkipPressed",
    "OnRouteReturnRequested",
    "BindScene",
    "_ExitTree",
)

FORBIDDEN_GDSCRIPT_PROD_SYMBOLS: tuple[str, ...] = (
    "ResolveRewardForTest",
    "SkipRemainingRewardsForTest",
    "SelectChoiceForTest",
    "ConfirmSelectedForTest",
    "SkipForTest",
    "GetRewardOfferSnapshotForScene",
    "_reward_selection_state_by_context",
)

REQUIRED_LOCALIZATION_KEYS: tuple[str, ...] = (
    "ui.reward.title",
    "ui.reward.confirm",
    "ui.reward.skip",
    "ui.reward.skip_all",
    "ui.menu.cancel",
)

TRANSLATION_FILES: tuple[str, ...] = (
    "Game.Godot/Translations/en.csv",
    "Game.Godot/Translations/zh-CN.csv",
)

INVARIANTS: dict[str, bool] = {
    "thin_adapter_scope_only": True,
    "native_scene_manual_regions_preserved": True,
    "runtime_verified": False,
    "flow_completed": False,
    "cumulative_milestone_completed": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}

_GD_FUNC_HEADER_RE = re.compile(r"^(?:static\s+)?func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_GD_TEST_FUNC_RE = re.compile(r"^func\s+(test_[A-Za-z0-9_]+)\s*\(", re.MULTILINE)
_GD_SKIP_MARKERS_RE = re.compile(
    r"\b(?:skip_test|mark_test_skipped|GDUNIT_SKIP|assert_not_yet_implemented)\b|@\s*(?:skip|ignore)\b",
    re.IGNORECASE,
)
_GD_GENERIC_FORTEST_RE = re.compile(
    r"""(?:\b[A-Za-z0-9_]*ForTest\b|["'][A-Za-z0-9_]*ForTest["'])"""
)
_GD_SNAPSHOT_CALL_RE = re.compile(r"\bGetRewardOfferSnapshotForScene\s*\(")
_GD_MUTABLE_STATE_RE = re.compile(r"\b_reward_selection_state_by_context\b")
_CS_FOR_TEST_ANY_RE = re.compile(
    r"""(?:\b[A-Za-z0-9_]*ForTest\b|["'][A-Za-z0-9_]*ForTest["'])"""
)
_XML_FORBIDDEN_ENTITY_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_CS_METHOD_DECL_RE_TMPL = r"\bpublic\s+(?:override\s+|virtual\s+|static\s+)?[A-Za-z0-9_<>.,:?\[\]\s]+\b{name}\s*\("


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _adapter_diagnostics_and_comments._diag(
        _OWNER, code, stage, entity_id, expected, actual, resume_ref,
    )
_strip_gd_comments = _bind_child(_adapter_diagnostics_and_comments._strip_gd_comments, _OWNER)
_extract_cs_method_body = _bind_child(_adapter_methods_and_scan._extract_cs_method_body, _OWNER)


def _find_gd_production_forbidden_hits(
    text: str,
    *,
    allow_snapshot_def: bool = False,
) -> list[dict[str, Any]]:
    """Scan GDScript outside explicit *ForTest function bodies for forbidden production hooks."""
    return _adapter_methods_and_scan._find_gd_production_forbidden_hits(
        _OWNER, text, allow_snapshot_def=allow_snapshot_def,
    )
_inspect_gdunit_suite = _bind_child(_adapter_gdunit_inputs._inspect_gdunit_suite, _OWNER)


def _validate_optional_log_report(root: Path, rel: Any, name: str, *, allow_xml: bool = False) -> tuple[str, Path]:
    return _adapter_gdunit_inputs._validate_optional_log_report(
        _OWNER, root, rel, name, allow_xml=allow_xml,
    )
_verify_ac1 = _bind_child(_adapter_source_verification._verify_ac1, _OWNER)
_verify_ac2 = _bind_child(_adapter_state_ownership._verify_ac2, _OWNER)
_verify_ac3 = _bind_child(_adapter_test_reverification._verify_ac3, _OWNER)
_verify_ac4 = _bind_child(_adapter_boundary_invariants._verify_ac4, _OWNER)
_verify_ac5 = _bind_child(_adapter_boundary_invariants._verify_ac5, _OWNER)


def validate_adapter_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    return _adapter_report_path.validate_adapter_report_path(_OWNER, root, report_rel)


def write_adapter_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    return _adapter_report_path.write_adapter_report(_OWNER, root, report_rel, payload)


def verify_reward_thin_adapter(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    gdunit_report: str | None = None,
    chapter7_report: str | None = None,
) -> dict[str, Any]:
    """Execute fast read-only Story 5.5 verification covering AC-1 through AC-5."""
    return _adapter_verification.verify_reward_thin_adapter(
        _OWNER, root, plan_id=plan_id, gdunit_report=gdunit_report, chapter7_report=chapter7_report,
    )
