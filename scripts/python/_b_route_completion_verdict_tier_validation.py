"""Completion verdict tier validation."""

from __future__ import annotations

from typing import Any


def _normalize_required_tier(_owner, kind: str, raw_level: str | None) -> str:
    lvl = str(raw_level or "").strip().lower()
    if lvl in {"engine-input", "scene-method", "static-wiring", "manual", "other-verification"}:
        return lvl
    if kind == "dotnet" or lvl in {"domain-integration", "domain-xunit"}:
        return "domain-xunit"
    if kind == "other_verification" or kind == "other-verification":
        return "other-verification"
    if kind == "manual":
        return "manual"
    if kind == "gdunit":
        return "godot-gdunit"
    return lvl or kind


def _tier_matches_strict(_owner, required_tier: str, actual_entry: dict[str, Any]) -> tuple[bool, str]:
    """Strict non-substitution check between required evidence tier and executed test entry."""
    actual_kind = str(actual_entry.get("kind") or "").strip().lower()
    actual_tier = _owner._normalize_required_tier(actual_kind, actual_entry.get("evidence_level"))
    req = _owner._normalize_required_tier(actual_kind if required_tier == "" else "", required_tier)

    if req == "manual":
        return False, "machine_evidence_cannot_satisfy_manual_obligation"
    if req == "engine-input":
        if actual_tier != "engine-input":
            return False, f"evidence_tier_substitution_forbidden:required=engine-input,actual={actual_tier}"
        auth = actual_entry.get("input_authenticity")
        if not isinstance(auth, dict) or auth.get("valid") is not True or auth.get("player_action_input_detected") is not True:
            return False, "engine_input_requires_verified_player_action_input"
        return True, "ok"
    if req == "scene-method":
        if actual_tier != "scene-method":
            return False, f"evidence_tier_substitution_forbidden:required=scene-method,actual={actual_tier}"
        return True, "ok"
    if req == "static-wiring":
        if actual_tier != "static-wiring":
            return False, f"evidence_tier_substitution_forbidden:required=static-wiring,actual={actual_tier}"
        return True, "ok"
    if req == "domain-xunit":
        if actual_tier != "domain-xunit" or actual_kind != "dotnet":
            return False, f"evidence_tier_substitution_forbidden:required=domain-xunit,actual={actual_tier}"
        return True, "ok"
    if req == "other-verification":
        if actual_tier != "other-verification" and actual_kind != "other_verification":
            return False, f"evidence_tier_substitution_forbidden:required=other-verification,actual={actual_tier}"
        return True, "ok"
    if req == "godot-gdunit":
        if actual_kind != "gdunit" or actual_tier not in {"godot-gdunit", "scene-method", "engine-input"}:
            return False, f"evidence_tier_substitution_forbidden:required=godot-gdunit,actual={actual_tier}"
        return True, "ok"
    if actual_tier != req:
        return False, f"evidence_tier_substitution_forbidden:required={req},actual={actual_tier}"
    return True, "ok"
