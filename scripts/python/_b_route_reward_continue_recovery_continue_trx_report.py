"""Continue trx report."""

from __future__ import annotations

def _count_continue_trx_results(
    _owner, tree_root, total_tests, total_failures, total_errors, total_skipped, executed_suites,
    counts_valid,
):
    counters = next((el for el in tree_root.findall(".//*") if _owner._local_tag(el) == "Counters"), None)
    if counters is not None:
        try:
            t_cnt = int(counters.attrib.get("total", 0))
            e_exec = int(counters.attrib.get("executed", t_cnt))
            p_cnt = int(counters.attrib.get("passed", 0))
            f_cnt = int(counters.attrib.get("failed", 0))
            err_cnt = int(counters.attrib.get("error", 0)) + int(counters.attrib.get("timeout", 0)) + int(counters.attrib.get("aborted", 0))
            s_cnt = int(counters.attrib.get("notExecuted", 0)) + int(counters.attrib.get("inconclusive", 0))
            counts_valid = min(t_cnt, e_exec, p_cnt, f_cnt, err_cnt, s_cnt) >= 0 and e_exec == t_cnt and p_cnt == t_cnt
            total_tests = t_cnt
            total_failures = f_cnt
            total_errors = err_cnt
            total_skipped = s_cnt
        except ValueError:
            counts_valid = False
    test_def_classes: dict[str, str] = {}
    for unit_el in tree_root.findall(".//*"):
        if _owner._local_tag(unit_el) == "UnitTest":
            uid = str(unit_el.attrib.get("id") or "").strip()
            if uid:
                tm = next((ch for ch in unit_el.findall(".//*") if _owner._local_tag(ch) == "TestMethod"), None)
                if tm is not None:
                    cname = str(tm.attrib.get("className") or "").strip()
                    if cname:
                        test_def_classes[uid] = cname
    for res_el in tree_root.findall(".//*"):
        if _owner._local_tag(res_el) == "UnitTestResult":
            outcome = str(res_el.attrib.get("outcome") or "").strip().lower()
            if outcome == "failed":
                total_failures += 1
            elif outcome in {"error", "timeout", "aborted"}:
                total_errors += 1
            elif outcome not in {"", "passed"}:
                total_skipped += 1
            tname = str(res_el.attrib.get("testName") or "").strip()
            if tname and outcome in {"", "passed"}:
                executed_suites.add(tname)
            tid = str(res_el.attrib.get("testId") or "").strip()
            if tid and tid in test_def_classes and outcome in {"", "passed"}:
                executed_suites.add(test_def_classes[tid])
    return total_tests, total_failures, total_errors, total_skipped, counts_valid
