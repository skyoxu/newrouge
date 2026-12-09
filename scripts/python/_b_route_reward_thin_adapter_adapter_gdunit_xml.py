"""Adapter gdunit xml."""

from __future__ import annotations

def _reverify_adapter_gdunit_xml(_owner, diagnostics, gdunit_info, norm_gd, target_gd):
    try:
        raw_xml = target_gd.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.PARSE_ERROR, _owner.codec.Stage.CONTENT, norm_gd, "readable UTF-8 GdUnit4 JUnit XML", str(exc)[:200], norm_gd))
        raw_xml = None
    if raw_xml is not None:
        if _owner._XML_FORBIDDEN_ENTITY_RE.search(raw_xml):
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, norm_gd, "XML without <!DOCTYPE or <!ENTITY declarations", "forbidden_xml_dtd_or_entity", norm_gd))
        else:
            try:
                tree_root = _owner.ET.fromstring(raw_xml)
                root_tag = tree_root.tag.split("}")[-1]
                if root_tag == "testsuite":
                    suites = [tree_root]
                elif root_tag == "testsuites":
                    suites = [el for el in tree_root.findall(".//*") if el.tag.split("}")[-1] == "testsuite"]
                else:
                    suites = []
                total_tests = 0
                total_fail = 0
                total_skip = 0
                counts_valid = bool(suites)
                executed_suites: set[str] = set()
                for ts in suites:
                    t_cnt = int(ts.attrib.get("tests", 0))
                    f_cnt = int(ts.attrib.get("failures", 0))
                    e_cnt = int(ts.attrib.get("errors", 0))
                    s_cnt = int(ts.attrib.get("skipped", 0))
                    if min(t_cnt, f_cnt, e_cnt, s_cnt) < 0:
                        counts_valid = False
                    total_tests += t_cnt
                    total_fail += f_cnt + e_cnt
                    total_skip += s_cnt
                    ts_name = str(ts.attrib.get("name") or "").strip()
                    if ts_name:
                        executed_suites.add(ts_name)
                    for tc in ts.findall(".//*"):
                        if tc.tag.split("}")[-1] != "testcase":
                            continue
                        for attr in ("classname", "class"):
                            cls_name = str(tc.attrib.get(attr) or "").strip()
                            if cls_name:
                                executed_suites.add(cls_name)
                missing_suites = [name for name in _owner.REQUIRED_GDUNIT_SUITE_NAMES if name not in executed_suites]
                gd_ok = counts_valid and total_tests > 0 and total_fail == 0 and total_skip == 0 and not missing_suites
                gdunit_info = {
                    "supplied": True,
                    "path": norm_gd,
                    "tests": total_tests,
                    "failures": total_fail,
                    "skipped": total_skip,
                    "missing_suites": missing_suites,
                    "status": "passed" if gd_ok else "blocked",
                }
                if not gd_ok:
                    diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, norm_gd, "tests>0, failures=0, skipped=0, and all 4 Reward suites present", gdunit_info, norm_gd))
            except (_owner.ET.ParseError, ValueError) as exc:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.PARSE_ERROR, _owner.codec.Stage.CONTENT, norm_gd, "valid GdUnit4 JUnit XML", str(exc)[:200], norm_gd))
    return gdunit_info
