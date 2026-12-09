"""Dual dimensions."""

from __future__ import annotations

from typing import Any


def _verify_dual_dimension_claims(_owner, diagnostics, matrix, env, invariants):
    dims = matrix.get("dimensions_schema")
    if not isinstance(dims, list) or tuple(dims) != _owner.REQUIRED_SEVEN_DIMENSIONS:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "seven_dimension_evidence_matrix.dimensions_schema", list(_owner.REQUIRED_SEVEN_DIMENSIONS), dims, _owner.EXPECTED_EVIDENCE_PATH))

    win_mouse = matrix.get("windows_os_does_not_prove_os_mouse_input")
    if (
        not isinstance(win_mouse, dict)
        or win_mouse.get("windows_host_verified") is not True
        or win_mouse.get("os_mouse_input_proven") is not False
        or win_mouse.get("new_os_mouse_automation_added") is not False
        or not _owner._is_nonempty_str(win_mouse.get("rationale"))
        or env.get("windows_os_proves_os_mouse_input") is not False
        or invariants.get("windows_os_proves_os_mouse_input") is not False
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "windows_os_does_not_prove_os_mouse_input",
            "Windows OS does NOT prove OS mouse input (os_mouse_input_proven=false, windows_os_proves_os_mouse_input=false)",
            {"win_mouse": win_mouse, "env_flag": env.get("windows_os_proves_os_mouse_input"), "inv_flag": invariants.get("windows_os_proves_os_mouse_input")},
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    stab = matrix.get("three_stability_classes")
    if not isinstance(stab, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "three_stability_classes", list(_owner.REQUIRED_STABILITY_CLASSES), type(stab).__name__, _owner.EXPECTED_EVIDENCE_PATH))
    else:
        for sname in _owner.REQUIRED_STABILITY_CLASSES:
            sdoc = stab.get(sname)
            if not isinstance(sdoc, dict) or not _owner._is_nonempty_str(sdoc.get("definition")) or not isinstance(sdoc.get("evidence_refs"), list) or not sdoc["evidence_refs"]:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"three_stability_classes.{sname}", "definition + nonempty evidence_refs", sdoc, _owner.EXPECTED_EVIDENCE_PATH))
    return dims


def _verify_ac7(_owner, evidence: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    matrix = evidence.get("seven_dimension_evidence_matrix")
    env = evidence.get("environment_and_snapshot") if isinstance(evidence.get("environment_and_snapshot"), dict) else {}
    invariants = evidence.get("invariants") if isinstance(evidence.get("invariants"), dict) else {}
    if not isinstance(matrix, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "seven_dimension_evidence_matrix", "dict", type(matrix).__name__, _owner.EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

    dims = _verify_dual_dimension_claims(_owner, diagnostics, matrix, env, invariants)

    six = matrix.get("six_evidence_and_input_classes")
    if not isinstance(six, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes", list(_owner.REQUIRED_SIX_EVIDENCE_CLASSES), type(six).__name__, _owner.EXPECTED_EVIDENCE_PATH))
    else:
        missing_six = [k for k in _owner.REQUIRED_SIX_EVIDENCE_CLASSES if not isinstance(six.get(k), dict)]
        if missing_six:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes", list(_owner.REQUIRED_SIX_EVIDENCE_CLASSES), {"missing": missing_six}, _owner.EXPECTED_EVIDENCE_PATH))
        else:
            if six["fixture_setup"].get("satisfies_flow_handoff_alone") is not False:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes.fixture_setup", False, six["fixture_setup"], _owner.EXPECTED_EVIDENCE_PATH))
            if six["static_wiring_and_compile"].get("satisfies_runtime_alone") is not False:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes.static_wiring_and_compile", False, six["static_wiring_and_compile"], _owner.EXPECTED_EVIDENCE_PATH))
            if six["scene_method"].get("satisfies_engine_input") is not False:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes.scene_method", False, six["scene_method"], _owner.EXPECTED_EVIDENCE_PATH))
            if six["engine_action_input"].get("covered") is not True or six["engine_action_input"].get("disconnected_binding_negative_proof") is not True:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes.engine_action_input", {"covered": True, "disconnected_binding_negative_proof": True}, six["engine_action_input"], _owner.EXPECTED_EVIDENCE_PATH))
            if six["os_mouse_uncovered"].get("covered") is not False or six["os_mouse_uncovered"].get("windows_os_proves_os_mouse_input") is not False:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes.os_mouse_uncovered", {"covered": False, "windows_os_proves_os_mouse_input": False}, six["os_mouse_uncovered"], _owner.EXPECTED_EVIDENCE_PATH))
            hv = six["human_visual_and_feel_pending"]
            if hv.get("covered") is not False or hv.get("status") != "manual_pending" or _owner.MANUAL_SIGNOFF_ID not in (hv.get("items") or []):
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "six_evidence_and_input_classes.human_visual_and_feel_pending", {"covered": False, "status": "manual_pending", "contains": _owner.MANUAL_SIGNOFF_ID}, hv, _owner.EXPECTED_EVIDENCE_PATH))

    entries = matrix.get("entries")
    if not isinstance(entries, list) or len(entries) < 4:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "seven_dimension_evidence_matrix.entries", "at least 4 complete 7-dimension entries", len(entries) if isinstance(entries, list) else type(entries).__name__, _owner.EXPECTED_EVIDENCE_PATH))
    else:
        for idx, row in enumerate(entries):
            if not isinstance(row, dict):
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, f"seven_dimension_evidence_matrix.entries[{idx}]", "dict", type(row).__name__, _owner.EXPECTED_EVIDENCE_PATH))
                continue
            missing_cols = [d for d in _owner.REQUIRED_SEVEN_DIMENSIONS if not row.get(d)]
            if missing_cols:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"seven_dimension_evidence_matrix.entries[{idx}]", list(_owner.REQUIRED_SEVEN_DIMENSIONS), {"missing_dimensions": missing_cols}, _owner.EXPECTED_EVIDENCE_PATH))

    return {
        "ok": len(diagnostics) == start_len,
        "dimensions_count": len(dims) if isinstance(dims, list) else 0,
        "entries_count": len(entries) if isinstance(entries, list) else 0,
        "windows_os_proves_os_mouse_input": False,
    }
