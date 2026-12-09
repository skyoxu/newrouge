"""Adapter reverification summary."""

from __future__ import annotations

from typing import Any


def _verify_adapter_chapter7_and_evidence(
    _owner, start_len, diagnostics, missing_guards, gdunit_info, root, chapter7_report, wiring,
):
    ch7_info: dict[str, _owner.Any] = {"supplied": False, "status": "not_supplied"}
    if chapter7_report is not None:
        norm_c7, _target_c7 = _owner._validate_optional_log_report(root, chapter7_report, "chapter7_report", allow_xml=False)
        ch7_info = {"supplied": True, "path": norm_c7, "status": "blocked"}
        parsed_c7 = _owner.reward_core._safe_read_json(root, norm_c7, diagnostics, allow_logs=True)
        if isinstance(parsed_c7, dict):
            target_task_ids = parsed_c7.get("target_task_ids")
            c7_ok = (
                parsed_c7.get("ok") is True
                and parsed_c7.get("route") == "B"
                and parsed_c7.get("target_flow_id") == _owner.EXPECTED_FLOW_ID
                and isinstance(target_task_ids, list)
                and _owner.EXPECTED_CONSUMER_TASK_ID in target_task_ids
                and parsed_c7.get("native_scene_manual_regions_preserved") is True
                and parsed_c7.get("flow_completed") is False
                and parsed_c7.get("cumulative_milestone_completed") is False
                and parsed_c7.get("runtime_verified") is False
                and parsed_c7.get("default_b_enabled") is False
                and parsed_c7.get("task_triplet_written", False) is False
            )
            ch7_info = {
                "supplied": True,
                "path": norm_c7,
                "ok": parsed_c7.get("ok"),
                "route": parsed_c7.get("route"),
                "target_flow_id": parsed_c7.get("target_flow_id"),
                "status": "passed" if c7_ok else "blocked",
            }
            if not c7_ok:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, norm_c7, "valid passed chapter7 slice report with honest invariants and Task 135 / FLOW match", ch7_info, norm_c7))

    supplied_statuses = [
        info["status"]
        for info in (gdunit_info, ch7_info)
        if info.get("supplied") is True
    ]
    if not supplied_statuses:
        real_engine_status = "not_supplied"
    elif all(st == "passed" for st in supplied_statuses):
        real_engine_status = "evidence_validated_pre_5_7"
    else:
        real_engine_status = "blocked"

    evidence_levels = {
        "static_wiring": {"status": "passed" if wiring.get("wiring_static_ok") else "blocked", "substitutes_for_runtime": False},
        "csharp_compile": {"status": "external_gate", "substitutes_for_runtime": False},
        "scene_method_unit": {"status": "external_gate", "substitutes_for_runtime": False},
        "real_engine_input": {
            "status": real_engine_status,
            "gdunit_report": gdunit_info,
            "chapter7_report": ch7_info,
            "upgrades_top_level_runtime_verified": False,
        },
    }
    return {
        "ok": len(diagnostics) == start_len,
        "fail_closed_guards_verified": len(missing_guards) == 0,
        "evidence_levels": evidence_levels,
        "runtime_verified": False,
    }
