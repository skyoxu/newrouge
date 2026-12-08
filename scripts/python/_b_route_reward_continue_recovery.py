"""Read-only Story 5.6 Reward re-entry and Continue boundary recovery verifier.

Verifies ADR-0032 two-boundary single-slot Reward Continue recovery, same-session
re-entry and adapter recreation determinism, post-settlement idempotency, combat
boundary and atomic .tmp write preservation, fail-closed corrupt/version/tamper
handling, strict evidence separation, xUnit/GdUnit4 suite coverage, and Story 5.7
handoff invariants without mutating any repository file.
"""
from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import _b_route_codec as codec
import _b_route_reward_continue_recovery_continue_actual_handoff as _continue_actual_handoff
import _b_route_reward_continue_recovery_continue_diagnostics as _continue_diagnostics
import _b_route_reward_continue_recovery_continue_optional_checks as _continue_optional_checks
import _b_route_reward_continue_recovery_continue_optional_report_paths as _continue_optional_report_paths
import _b_route_reward_continue_recovery_continue_owner_contract as _continue_owner_contract
import _b_route_reward_continue_recovery_continue_report_parsing as _continue_report_parsing
import _b_route_reward_continue_recovery_continue_report_paths as _continue_report_paths
import _b_route_reward_continue_recovery_continue_runtime_contract as _continue_runtime_contract
import _b_route_reward_continue_recovery_continue_source_boundary as _continue_source_boundary
import _b_route_reward_continue_recovery_continue_source_tokens as _continue_source_tokens
import _b_route_reward_continue_recovery_continue_verification as _continue_verification
import _b_route_reward_continue_recovery_continue_xunit_inspection as _continue_xunit_inspection
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_observability as observability
import _b_route_reward_core_commands as reward_core
import _b_route_reward_thin_adapter as reward_adapter

SCHEMA_VERSION = "newrouge.b-route-reward-continue-recovery.v1"
STORY_KEY_ID = "5-6"

DEFAULT_PLAN_ID = reward_core.DEFAULT_PLAN_ID
EXPECTED_PRODUCER_TASK_ID = reward_core.EXPECTED_PRODUCER_TASK_ID
EXPECTED_CONSUMER_TASK_ID = reward_core.EXPECTED_CONSUMER_TASK_ID
EXPECTED_FLOW_ID = reward_core.EXPECTED_FLOW_ID
EXPECTED_LOGICAL_FLOW_KEY = reward_core.EXPECTED_LOGICAL_FLOW_KEY

ADR_0032_PATH = "docs/adr/ADR-0032-save-resume-determinism.md"
MAIN_MENU_CS_PATH = "Game.Godot/Scripts/UI/MainMenu.cs"

NEW_XUNIT_SUITE_PATH = "Game.Core.Tests/Services/Reward/RewardContinueBoundaryRecoveryTests.cs"
NEW_GDUNIT_SUITE_PATH = "Tests.Godot/tests/Scenes/Reward/test_reward_continue_and_reentry_boundary.gd"

EXISTING_XUNIT_OFFER_SAVE_SUITES: tuple[str, ...] = (
    "Game.Core.Tests/Services/RewardOfferLockingServiceTests.cs",
    "Game.Core.Tests/Services/OfferServiceDeterminismTests.cs",
    "Game.Core.Tests/Services/SaveServiceAtomicWriteTests.cs",
)

EXISTING_GDUNIT_CONTINUE_SUITES: tuple[str, ...] = (
    "Tests.Godot/tests/Integration/test_reward_offer_lock_persist_reenter.gd",
    "Tests.Godot/tests/UI/test_main_menu_continue_blocked_message.gd",
    "Tests.Godot/tests/Integration/test_headless_resume_repeatability.gd",
)

REQUIRED_XUNIT_SUITE_NAME = "RewardContinueBoundaryRecoveryTests"
REQUIRED_GDUNIT_SUITE_NAME = "test_reward_continue_and_reentry_boundary"

INVARIANTS: dict[str, bool] = {
    "continue_boundary_scope_only": True,
    "runtime_verified": False,
    "flow_completed": False,
    "cumulative_milestone_completed": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "mid_combat_autosave_added": False,
    "speed_or_cost_gate_used": False,
}

_CS_FORTEST_DECL_RE = re.compile(
    r"\bpublic\s+(?:override\s+|virtual\s+|static\s+)?[A-Za-z0-9_<>.,:?\[\]\s]+\b[A-Za-z0-9_]*ForTest(?:\s*<[^>\n]+>)?\s*\("
)
_CS_FORTEST_CALL_RE = re.compile(r"\b[A-Za-z0-9_]+ForTest\s*(?:<[^>\n]+>\s*)?\(")
_CS_FORTEST_STRING_DISPATCH_RE = re.compile(
    r"""(?:\.\s*Call(?:Deferred)?|\bHasMethod)\s*\(\s*["'][^"'\n]*ForTest["']|["'][A-Za-z0-9_]+ForTest["']"""
)
_CS_FORTEST_DELEGATE_REF_RE = re.compile(r"\b[A-Za-z0-9_]+ForTest\b")
_MAIN_MENU_LEGACY_FORTEST_FIELDS: frozenset[str] = frozenset({
    "_quitIntentReachedForTest",
    "_hasQuitRequestCallbackForTest",
    "_quitRequestCallbackForTest",
    "_lastDialogFocusPreferenceForTest",
})
_CS_SKIP_ATTR_RE = re.compile(r"\[\s*(?:Fact|Theory)\s*\([^\]]*\bSkip\s*=", re.IGNORECASE | re.DOTALL)
_MID_COMBAT_SAVE_RE = re.compile(
    r"\b(?:combat_mid_turn|mid_combat_autosave|combat_turn_save|combat_mid_save|SaveMidCombat)\b",
    re.IGNORECASE,
)


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return _continue_diagnostics._diag(_OWNER, code, stage, entity_id, expected, actual, resume_ref)
_strip_cs_comments_safe = _bind_child(_continue_source_tokens._strip_cs_comments_safe, _OWNER)
_strip_cs_fortest_methods = _bind_child(_continue_source_tokens._strip_cs_fortest_methods, _OWNER)


def _find_cs_production_forbidden_hits(
    clean_text: str,
    *,
    allow_fortest_decls: bool,
    allowed_legacy_fields: frozenset[str] = frozenset(),
) -> list[str]:
    return _continue_source_tokens._find_cs_production_forbidden_hits(
        _OWNER, clean_text, allow_fortest_decls=allow_fortest_decls,
        allowed_legacy_fields=allowed_legacy_fields,
    )
_inspect_xunit_suite = _bind_child(_continue_xunit_inspection._inspect_xunit_suite, _OWNER)
_validate_optional_report_path = _bind_child(_continue_optional_report_paths._validate_optional_report_path, _OWNER)
_local_tag = _bind_child(_continue_optional_report_paths._local_tag, _OWNER)
_suite_name_matches = _bind_child(_continue_optional_report_paths._suite_name_matches, _OWNER)
_collect_json_strings = _bind_child(_continue_optional_report_paths._collect_json_strings, _OWNER)
_parse_optional_test_report = _bind_child(_continue_report_parsing._parse_optional_test_report, _OWNER)
_verify_ac1 = _bind_child(_continue_source_boundary._verify_ac1, _OWNER)
_verify_ac2 = _bind_child(_continue_owner_contract._verify_ac2, _OWNER)
_verify_ac3 = _bind_child(_continue_runtime_contract._verify_ac3, _OWNER)
_verify_ac4 = _bind_child(_continue_optional_checks._verify_ac4, _OWNER)
_verify_ac5 = _bind_child(_continue_actual_handoff._verify_ac5, _OWNER)


def validate_continue_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    return _continue_report_paths.validate_continue_report_path(_OWNER, root, report_rel)


def write_continue_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    return _continue_report_paths.write_continue_report(_OWNER, root, report_rel, payload)


def verify_reward_continue_recovery(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    xunit_report: str | None = None,
    gdunit_report: str | None = None,
) -> dict[str, Any]:
    """Execute fast read-only Story 5.6 verification covering AC-1 through AC-5."""
    return _continue_verification.verify_reward_continue_recovery(
        _OWNER, root, plan_id=plan_id, xunit_report=xunit_report, gdunit_report=gdunit_report,
    )
