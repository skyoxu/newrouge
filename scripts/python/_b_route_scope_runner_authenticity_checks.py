"""Scope runner authenticity checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_scope_runner_authenticity_inputs as _authenticity_inputs


def _classify_gdunit_input_markers(_owner, texts):
    construct_markers: list[str] = []
    dispatch_markers: list[str] = []
    fixture_markers: list[str] = []
    readonly_observer_markers: list[str] = []
    backdoor_matches: list[str] = []

    def _enclosing_gd_func(text: str, pos: int) -> str:
        cur_func = ""
        for line in text[:pos].splitlines():
            if not line or line[0].isspace():
                continue
            fm = _owner._GD_TOP_FUNC_RE.match(line)
            if fm:
                cur_func = fm.group(1)
            elif not line.startswith("@"):
                cur_func = ""
        return cur_func

    def _classify_backdoor_match(rel: str, text: str, m: re.Match[str]) -> None:
        marker = f"{rel}:{m.group(0).strip()}"
        method_name = m.group(1) if m.lastindex else ""
        if method_name:
            if _owner._READONLY_FOR_TEST_PREFIX_RE.match(method_name):
                if marker not in readonly_observer_markers:
                    readonly_observer_markers.append(marker)
                return
            if _enclosing_gd_func(text, m.start()) in _owner._GD_FIXTURE_LIFECYCLE_FUNCS:
                if marker not in fixture_markers:
                    fixture_markers.append(marker)
                return
        if marker not in backdoor_matches:
            backdoor_matches.append(marker)

    for rel, no_comments, masked in texts:
        for pat in _owner._ENGINE_INPUT_CONSTRUCT_PATTERNS:
            for m in pat.finditer(masked):
                marker = f"{rel}:{m.group(0).strip()}"
                if marker not in construct_markers:
                    construct_markers.append(marker)
        for pat in _owner._ENGINE_INPUT_DISPATCH_PATTERNS:
            for m in pat.finditer(masked):
                marker = f"{rel}:{m.group(0).strip()}"
                if marker not in dispatch_markers:
                    dispatch_markers.append(marker)
        for pat in _owner._FIXTURE_SETUP_PATTERNS:
            for m in pat.finditer(masked):
                marker = f"{rel}:{m.group(0).strip()}"
                if marker not in fixture_markers:
                    fixture_markers.append(marker)
        for pat in _owner._FORBIDDEN_BACKDOOR_MASKED_PATTERNS:
            for m in pat.finditer(masked):
                _classify_backdoor_match(rel, masked, m)
        for pat in _owner._FORBIDDEN_BACKDOOR_RAW_PATTERNS:
            for m in pat.finditer(no_comments):
                _classify_backdoor_match(rel, no_comments, m)

    input_markers = construct_markers + [m for m in dispatch_markers if m not in construct_markers]
    player_action = bool(construct_markers) and bool(dispatch_markers)
    fixture_setup = bool(fixture_markers)
    forbidden = bool(backdoor_matches)
    return (construct_markers, dispatch_markers, fixture_markers, readonly_observer_markers,
            backdoor_matches, input_markers, player_action, fixture_setup, forbidden)


def inspect_gdunit_input_authenticity(
    _owner, snapshot_root: Path, test_path: str, evidence_level: str,
) -> dict[str, Any]:
    """Inspect a GdUnit4 .gd test (and preloaded helpers) for real engine input vs fixture/backdoor."""
    tier = _owner.normalize_evidence_tier("gdunit", evidence_level)
    target = _owner.safe_path(snapshot_root, test_path)
    if not target.is_file():
        return {
            "checked": True,
            "evidence_tier": tier,
            "valid": False,
            "player_action_input_detected": False,
            "fixture_setup_detected": False,
            "forbidden_backdoor_detected": False,
            "backdoor_matches": [],
            "input_markers": [],
            "fixture_markers": [],
            "inspected_files": [test_path],
            "reason": "test_file_missing_in_snapshot",
        }

    texts = _authenticity_inputs._read_transitive_gdunit_sources(_owner, test_path, snapshot_root)
    (construct_markers, dispatch_markers, fixture_markers, readonly_observer_markers,
     backdoor_matches, input_markers, player_action, fixture_setup, forbidden) = _classify_gdunit_input_markers(_owner, texts)

    valid = True
    reason = "verified"
    if tier == "engine-input":
        if forbidden:
            valid = False
            reason = "forbidden_test_backdoor_or_signal_spoof_detected"
        elif not player_action:
            valid = False
            reason = "engine_input_missing_real_player_input_event"

    return {
        "checked": True,
        "evidence_tier": tier,
        "valid": valid,
        "player_action_input_detected": player_action,
        "input_construct_detected": bool(construct_markers),
        "input_dispatch_detected": bool(dispatch_markers),
        "fixture_setup_detected": fixture_setup,
        "forbidden_backdoor_detected": forbidden,
        "backdoor_matches": backdoor_matches,
        "readonly_observer_markers": readonly_observer_markers,
        "input_markers": input_markers,
        "fixture_markers": fixture_markers,
        "inspected_files": [rel for rel, _, _ in texts],
        "reason": reason,
    }
