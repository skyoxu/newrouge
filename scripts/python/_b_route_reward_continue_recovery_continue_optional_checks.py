"""Continue optional checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_continue_fail_closed_paths(_owner, diagnostics, menu_clean, bridge_clean):
    eval_body = _owner.reward_adapter._extract_cs_method_body(menu_clean, "private ContinueLoadValidationResult EvaluateContinueLoad(")
    menu_fail_closed_ok = bool(
        eval_body
        and "FileAccess.ModeFlags.Read" in eval_body
        and "ModeFlags.Write" not in eval_body
        and "File.Write" not in eval_body
        and '"invalid_integrity"' in eval_body
        and '"migration_failed"' in eval_body
        and "RewardCommandErrorCodes.ValidationFailedSave" in menu_clean
        and '"unsupported_resume_target"' in menu_clean
        and 'normalized.Contains("reward"' in menu_clean
    )
    if not menu_fail_closed_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.MAIN_MENU_CS_PATH, "read-only fail-closed EvaluateContinueLoad + legacy reward unsupported_resume_target compatibility", "missing_fail_closed_guard", _owner.MAIN_MENU_CS_PATH))

    val_body = _owner.reward_adapter._extract_cs_method_body(bridge_clean, "public static RewardEnvelopeValidationOutcome ValidateRewardEnvelopeRoot(")
    restore_body = _owner.reward_adapter._extract_cs_method_body(bridge_clean, "public global::Godot.Collections.Dictionary RestoreContinueFromSlot(")
    session_integrity_ok = bool(
        val_body
        and '"session_context_json"' in val_body
        and '"session_integrity_hash"' in val_body
        and "ComputeSha256Hex(sessionContextJson)" in val_body
        and "sessionContext.ContextId" in val_body
        and "restoredSnapshot.OfferContextId" in val_body
        and "ValidateSessionEntriesAgainstSnapshot(" in val_body
        and "sessionContext" in val_body
        and "restoredSnapshot" in val_body
    )
    bridge_fail_closed_ok = bool(
        val_body
        and restore_body
        and session_integrity_ok
        and "RewardContinueFailureCategory.Corrupt" in val_body
        and "RewardContinueFailureCategory.VersionIncompatible" in val_body
        and "RewardContinueFailureCategory.ValidationFailed" in val_body
        and "File.Write" not in val_body
        and "File.Write" not in restore_body
        and "File.Move" not in restore_body
        and "File.Delete" not in restore_body
    )
    if not bridge_fail_closed_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.SESSION_BRIDGE_PATH, "fail-closed Corrupt/VersionIncompatible/ValidationFailed validation requiring session_context_json + session_integrity_hash + sessionContext/restoredSnapshot cross-check without mutating autosave_slot.json", {"session_context_cross_check_verified": session_integrity_ok}, _owner.reward_adapter.SESSION_BRIDGE_PATH))
    return menu_fail_closed_ok, session_integrity_ok, bridge_fail_closed_ok


def _verify_continue_optional_test_witnesses(
    _owner, start_len, diagnostics, menu_clean, menu_fail_closed_ok, session_integrity_ok,
    bridge_fail_closed_ok, xunit_report, root, gdunit_report,
):
    xunit_info: dict[str, _owner.Any] = {"supplied": False, "status": "not_supplied", "substitutes_for_runtime": False}
    if xunit_report is not None:
        xunit_info = {
            **_owner._parse_optional_test_report(
                root,
                xunit_report,
                "xunit_report",
                allowed_suffixes=(".trx", ".xml", ".json"),
                required_suite_name=_owner.REQUIRED_XUNIT_SUITE_NAME,
                diagnostics=diagnostics,
            ),
            "substitutes_for_runtime": False,
        }

    gdunit_info: dict[str, _owner.Any] = {"supplied": False, "status": "not_supplied", "upgrades_top_level_runtime_verified": False}
    if gdunit_report is not None:
        gdunit_info = {
            **_owner._parse_optional_test_report(
                root,
                gdunit_report,
                "gdunit_report",
                allowed_suffixes=(".xml", ".json"),
                required_suite_name=_owner.REQUIRED_GDUNIT_SUITE_NAME,
                diagnostics=diagnostics,
            ),
            "upgrades_top_level_runtime_verified": False,
        }

    return {
        "ok": len(diagnostics) == start_len,
        "fail_closed_categories_verified": menu_fail_closed_ok and bridge_fail_closed_ok,
        "session_context_cross_check_verified": session_integrity_ok,
        "legacy_reward_pick_compatibility_preserved": 'normalized.Contains("reward"' in menu_clean and '"unsupported_resume_target"' in menu_clean,
        "evidence_separation": {
            "dotnet_unit": xunit_info,
            "gdunit_engine_input": gdunit_info,
        },
        "runtime_verified": False,
    }


def _verify_ac4(_owner, root: Path, sources: dict[str, str], xunit_report: str | None, gdunit_report: str | None, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    menu_clean = _owner._strip_cs_comments_safe(sources.get(_owner.MAIN_MENU_CS_PATH, ""))
    bridge_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_adapter.SESSION_BRIDGE_PATH, ""))

    menu_fail_closed_ok, session_integrity_ok, bridge_fail_closed_ok = _verify_continue_fail_closed_paths(
        _owner, diagnostics, menu_clean, bridge_clean,
    )

    return _verify_continue_optional_test_witnesses(
        _owner, start_len, diagnostics, menu_clean, menu_fail_closed_ok, session_integrity_ok,
        bridge_fail_closed_ok, xunit_report, root, gdunit_report,
    )
