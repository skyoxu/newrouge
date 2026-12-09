"""Continue report parsing."""

from __future__ import annotations

from _b_route_reward_continue_recovery_continue_xml_report import _parse_continue_xml_report
from pathlib import Path
from typing import Any


def _count_continue_json_results(_owner, recs):
    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    counts_valid = bool(recs)
    seen_suites: set[str] = set()
    for rec in recs:
        if not all(key in rec for key in ("tests", "failures", "errors", "skipped")):
            counts_valid = False
            break
        t_val = rec["tests"]
        f_val = rec["failures"]
        e_val = rec["errors"]
        s_val = rec["skipped"]
        if not all(type(v) is int and v >= 0 for v in (t_val, f_val, e_val, s_val)):
            counts_valid = False
            break
        if "passed" in rec:
            p_val = rec["passed"]
            if type(p_val) is not int or p_val != t_val:
                counts_valid = False
                break
        if "failed" in rec:
            failed_val = rec["failed"]
            if type(failed_val) is not int or failed_val != 0:
                counts_valid = False
                break
        total_tests += t_val
        total_failures += f_val
        total_errors += e_val
        total_skipped += s_val
        for key in ("suite", "suite_name", "name"):
            sval = rec.get(key)
            if type(sval) is str and sval.strip():
                seen_suites.add(sval.strip())
        suites_val = rec.get("suites")
        if isinstance(suites_val, list):
            for item in suites_val:
                if type(item) is str and item.strip():
                    seen_suites.add(item.strip())
                elif isinstance(item, dict):
                    for skey in ("name", "suite", "suite_name"):
                        if type(item.get(skey)) is str and item[skey].strip():
                            seen_suites.add(item[skey].strip())
        test_names_val = rec.get("test_names")
        if isinstance(test_names_val, list):
            for item in test_names_val:
                if type(item) is str and item.strip():
                    seen_suites.add(item.strip())
    return total_tests, total_failures, total_errors, total_skipped, counts_valid, seen_suites


def _summarize_continue_json_evidence(
    _owner, norm, diagnostics, total_tests, total_failures, total_errors, total_skipped, counts_valid,
    required_suite_name, parsed, seen_suites,
):
    all_json_strings: list[str] = []
    _owner._collect_json_strings(parsed, all_json_strings)
    suite_token_re = (
        _owner.re.compile(rf"(?<![A-Za-z0-9_]){_owner.re.escape(required_suite_name)}(?![A-Za-z0-9_])")
        if required_suite_name is not None
        else None
    )
    suite_ok = required_suite_name is None or any(
        _owner._suite_name_matches(candidate, required_suite_name) for candidate in seen_suites
    ) or (
        suite_token_re is not None and any(suite_token_re.search(s) is not None for s in all_json_strings)
    )
    ok = counts_valid and total_tests > 0 and total_failures == 0 and total_errors == 0 and total_skipped == 0 and suite_ok
    info = {
        "supplied": True,
        "path": norm,
        "tests": total_tests,
        "failures": total_failures,
        "errors": total_errors,
        "skipped": total_skipped,
        "required_suite_present": suite_ok,
        "status": "passed" if ok else "blocked",
    }
    if not ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, norm, "strict non-negative integer tests>0, failures=0, errors=0, skipped=0, passed==tests if present, and required suite present", info, norm))
    return info


def _parse_optional_test_report(_owner, root: Path, rel: str, name: str, *, allowed_suffixes: tuple[str, ...], required_suite_name: str | None, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    norm, target = _owner._validate_optional_report_path(root, rel, name, allowed_suffixes=allowed_suffixes)
    if norm.endswith((".xml", ".trx")):
        return _parse_continue_xml_report(_owner, target, norm, name, diagnostics, required_suite_name)

    parsed = _owner.reward_core._safe_read_json(root, norm, diagnostics, allow_logs=True)
    if not isinstance(parsed, dict):
        return {"supplied": True, "path": norm, "status": "blocked"}
    if "ui_evidence" in parsed:
        raw_recs = parsed.get("ui_evidence")
        recs = raw_recs if isinstance(raw_recs, list) and raw_recs and all(isinstance(r, dict) for r in raw_recs) else []
    else:
        recs = [parsed]
    total_tests, total_failures, total_errors, total_skipped, counts_valid, seen_suites = _count_continue_json_results(
        _owner, recs,
    )

    return _summarize_continue_json_evidence(
        _owner, norm, diagnostics, total_tests, total_failures, total_errors, total_skipped,
        counts_valid, required_suite_name, parsed, seen_suites,
    )
