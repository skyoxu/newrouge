"""Continue xml report."""

from __future__ import annotations

from _b_route_reward_continue_recovery_continue_trx_report import _count_continue_trx_results
from _b_route_reward_continue_recovery_continue_xunit_report import _count_continue_xunit_results


def _parse_continue_xml_report(_owner, target, norm, name, diagnostics, required_suite_name):
    try:
        raw_xml = target.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.PARSE_ERROR, _owner.codec.Stage.CONTENT, norm, "readable UTF-8 XML/TRX test report", str(exc)[:200], norm))
        return {"supplied": True, "path": norm, "status": "blocked"}
    if _owner.reward_adapter._XML_FORBIDDEN_ENTITY_RE.search(raw_xml):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, norm, "XML without <!DOCTYPE or <!ENTITY declarations", "forbidden_xml_dtd_or_entity", norm))
        return {"supplied": True, "path": norm, "status": "blocked"}
    try:
        tree_root = _owner.ET.fromstring(raw_xml)
    except _owner.ET.ParseError as exc:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.PARSE_ERROR, _owner.codec.Stage.CONTENT, norm, "valid XML/TRX test report", str(exc)[:200], norm))
        return {"supplied": True, "path": norm, "status": "blocked"}

    root_tag = _owner._local_tag(tree_root)
    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    executed_suites: set[str] = set()
    counts_valid = False

    if root_tag in {"testsuite", "testsuites"}:
        total_tests, total_failures, total_errors, total_skipped, counts_valid = _count_continue_xunit_results(
            _owner, tree_root, root_tag, total_tests, total_failures, total_errors, total_skipped,
            executed_suites,
        )
    elif root_tag == "TestRun":
        (total_tests, total_failures, total_errors, total_skipped, counts_valid) = _count_continue_trx_results(
            _owner, tree_root, total_tests, total_failures, total_errors, total_skipped, executed_suites,
            counts_valid,
        )

    suite_ok = required_suite_name is None or any(
        _owner._suite_name_matches(candidate, required_suite_name) for candidate in executed_suites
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
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, norm, "valid report with tests>0, failures=0, errors=0, skipped=0, and required suite present", info, norm))
    return info
