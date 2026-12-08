"""Dual receipt test inputs."""

from __future__ import annotations

def _verify_dual_receipt_test_entry(
    _owner, diagnostics, total_engine_input_tests, rec_rel, engine_input_tests, idx_t, test_entry,
):
    if not isinstance(test_entry, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.CONTENT,
            f"{rec_rel}:executed_tests[{idx_t}]",
            "dict test entry",
            type(test_entry).__name__,
            rec_rel,
        ))
        return True, engine_input_tests, total_engine_input_tests, None, None
    tid = str(test_entry.get("id") or "")
    status = test_entry.get("status")
    failed_c = test_entry.get("failed_cases", 0)
    skipped_c = test_entry.get("skipped_cases", 0)
    passed_c = test_entry.get("passed_cases", 0)
    if status != "passed" or failed_c != 0 or skipped_c != 0 or (type(passed_c) is not int or passed_c <= 0):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            f"{rec_rel}:{tid}",
            "passed test entry with passed_cases>0, failed_cases=0, skipped_cases=0",
            {"status": status, "passed_cases": passed_c, "failed_cases": failed_c, "skipped_cases": skipped_c},
            rec_rel,
        ))
    if test_entry.get("evidence_level") == "engine-input":
        engine_input_tests += 1
        total_engine_input_tests += 1
        ia = test_entry.get("input_authenticity")
        if not isinstance(ia, dict) or ia.get("valid") is not True or ia.get("player_action_input_detected") is not True:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"{rec_rel}:{tid}",
                "engine-input test with input_authenticity.valid=true and player_action_input_detected=true",
                ia,
                rec_rel,
            ))
    rpaths = test_entry.get("report_paths")
    if not isinstance(rpaths, list) or not rpaths:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            f"{rec_rel}:{tid}:report_paths",
            "nonempty report_paths referencing raw test reports",
            rpaths,
            rec_rel,
        ))
        return True, engine_input_tests, total_engine_input_tests, None, None
    return False, engine_input_tests, total_engine_input_tests, tid, rpaths
