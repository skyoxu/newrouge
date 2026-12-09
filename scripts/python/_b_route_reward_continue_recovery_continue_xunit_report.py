"""Continue xunit report."""

from __future__ import annotations

def _count_continue_xunit_results(
    _owner, tree_root, root_tag, total_tests, total_failures, total_errors, total_skipped,
    executed_suites,
):
    all_suites = (
        [tree_root] + [el for el in tree_root.findall(".//*") if _owner._local_tag(el) == "testsuite"]
        if root_tag == "testsuite"
        else [el for el in tree_root.findall(".//*") if _owner._local_tag(el) == "testsuite"]
    )
    leaf_suites = [
        ts for ts in all_suites
        if not any(_owner._local_tag(desc) == "testsuite" for desc in ts.findall(".//*"))
    ]
    all_testcases = [el for el in tree_root.findall(".//*") if _owner._local_tag(el) == "testcase"]
    counts_valid = bool(leaf_suites)
    try:
        root_failures = 0
        root_errors = 0
        root_skipped = 0
        if root_tag == "testsuites":
            rt = int(tree_root.attrib.get("tests", 0))
            root_failures = int(tree_root.attrib.get("failures", 0))
            root_errors = int(tree_root.attrib.get("errors", 0))
            root_skipped = int(tree_root.attrib.get("skipped", 0))
            if min(rt, root_failures, root_errors, root_skipped) < 0:
                counts_valid = False

        max_suite_failures = 0
        max_suite_errors = 0
        max_suite_skipped = 0
        for ts in all_suites:
            t_cnt = int(ts.attrib.get("tests", 0))
            f_cnt = int(ts.attrib.get("failures", 0))
            e_cnt = int(ts.attrib.get("errors", 0))
            s_cnt = int(ts.attrib.get("skipped", 0))
            if min(t_cnt, f_cnt, e_cnt, s_cnt) < 0:
                counts_valid = False
            max_suite_failures = max(max_suite_failures, f_cnt)
            max_suite_errors = max(max_suite_errors, e_cnt)
            max_suite_skipped = max(max_suite_skipped, s_cnt)
            ts_name = str(ts.attrib.get("name") or "").strip()
            if ts_name:
                executed_suites.add(ts_name)

        leaf_tests = sum(int(ts.attrib.get("tests", 0)) for ts in leaf_suites)
        leaf_failures = sum(int(ts.attrib.get("failures", 0)) for ts in leaf_suites)
        leaf_errors = sum(int(ts.attrib.get("errors", 0)) for ts in leaf_suites)
        leaf_skipped = sum(int(ts.attrib.get("skipped", 0)) for ts in leaf_suites)

        tc_failures = 0
        tc_errors = 0
        tc_skipped = 0
        for tc in all_testcases:
            child_tags = {_owner._local_tag(ch) for ch in list(tc)}
            if "failure" in child_tags:
                tc_failures += 1
            if "error" in child_tags:
                tc_errors += 1
            if "skipped" in child_tags:
                tc_skipped += 1
            for attr in ("classname", "class"):
                cls_name = str(tc.attrib.get(attr) or "").strip()
                if cls_name:
                    executed_suites.add(cls_name)

        total_tests = len(all_testcases) if all_testcases else leaf_tests
        total_failures = max(tc_failures, leaf_failures, root_failures, max_suite_failures)
        total_errors = max(tc_errors, leaf_errors, root_errors, max_suite_errors)
        total_skipped = max(tc_skipped, leaf_skipped, root_skipped, max_suite_skipped)
    except ValueError:
        counts_valid = False
    return total_tests, total_failures, total_errors, total_skipped, counts_valid
