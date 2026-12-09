"""Adapter gdunit summary."""

from __future__ import annotations

def _reverify_adapter_gdunit_json(_owner, diagnostics, gdunit_info, norm_gd, root):
    parsed_gd = _owner.reward_core._safe_read_json(root, norm_gd, diagnostics, allow_logs=True)
    if isinstance(parsed_gd, dict):
        if "ui_evidence" in parsed_gd:
            raw_recs = parsed_gd.get("ui_evidence")
            recs = raw_recs if isinstance(raw_recs, list) and raw_recs and all(isinstance(r, dict) for r in raw_recs) else []
        else:
            recs = [parsed_gd]
        total_tests = 0
        total_fail = 0
        total_skip = 0
        counts_valid = bool(recs)
        for rec in recs:
            t_val = rec.get("tests")
            f_val = rec.get("failures", 0)
            e_val = rec.get("errors", 0)
            s_val = rec.get("skipped", 0)
            if not all(type(v) is int and v >= 0 for v in (t_val, f_val, e_val, s_val)):
                counts_valid = False
                break
            total_tests += t_val
            total_fail += f_val + e_val
            total_skip += s_val
        gd_ok = counts_valid and total_tests > 0 and total_fail == 0 and total_skip == 0
        gdunit_info = {
            "supplied": True,
            "path": norm_gd,
            "tests": total_tests,
            "failures": total_fail,
            "skipped": total_skip,
            "status": "passed" if gd_ok else "blocked",
        }
        if not gd_ok:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, norm_gd, "strict non-negative integer tests>0, failures=0, errors=0, skipped=0", gdunit_info, norm_gd))
    return gdunit_info
