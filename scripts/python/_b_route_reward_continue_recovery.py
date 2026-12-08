"""Read-only Story 5.6 Reward re-entry and Continue boundary recovery verifier.

Verifies ADR-0032 two-boundary single-slot Reward Continue recovery, same-session
re-entry and adapter recreation determinism, post-settlement idempotency, combat
boundary and atomic .tmp write preservation, fail-closed corrupt/version/tamper
handling, strict evidence separation, xUnit/GdUnit4 suite coverage, and Story 5.7
handoff invariants without mutating any repository file.
"""
from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import _b_route_codec as codec
import _b_route_observability as observability
import _b_route_reward_core_commands as reward_core
import _b_route_reward_thin_adapter as reward_adapter

SCHEMA_VERSION = "newrouge.b-route-reward-continue-recovery.v1"
STORY_KEY_ID = "5-6"

DEFAULT_PLAN_ID = reward_core.DEFAULT_PLAN_ID
EXPECTED_PRODUCER_TASK_ID = reward_core.EXPECTED_PRODUCER_TASK_ID
EXPECTED_CONSUMER_TASK_ID = reward_core.EXPECTED_CONSUMER_TASK_ID
EXPECTED_FLOW_ID = reward_core.EXPECTED_FLOW_ID
EXPECTED_LOGICAL_FLOW_KEY = reward_core.EXPECTED_LOGICAL_FLOW_KEY

ADR_0032_PATH = "docs/adr/ADR-0032-save-resume-determinism.md"
MAIN_MENU_CS_PATH = "Game.Godot/Scripts/UI/MainMenu.cs"

NEW_XUNIT_SUITE_PATH = "Game.Core.Tests/Services/Reward/RewardContinueBoundaryRecoveryTests.cs"
NEW_GDUNIT_SUITE_PATH = "Tests.Godot/tests/Scenes/Reward/test_reward_continue_and_reentry_boundary.gd"

EXISTING_XUNIT_OFFER_SAVE_SUITES: tuple[str, ...] = (
    "Game.Core.Tests/Services/RewardOfferLockingServiceTests.cs",
    "Game.Core.Tests/Services/OfferServiceDeterminismTests.cs",
    "Game.Core.Tests/Services/SaveServiceAtomicWriteTests.cs",
)

EXISTING_GDUNIT_CONTINUE_SUITES: tuple[str, ...] = (
    "Tests.Godot/tests/Integration/test_reward_offer_lock_persist_reenter.gd",
    "Tests.Godot/tests/UI/test_main_menu_continue_blocked_message.gd",
    "Tests.Godot/tests/Integration/test_headless_resume_repeatability.gd",
)

REQUIRED_XUNIT_SUITE_NAME = "RewardContinueBoundaryRecoveryTests"
REQUIRED_GDUNIT_SUITE_NAME = "test_reward_continue_and_reentry_boundary"

INVARIANTS: dict[str, bool] = {
    "continue_boundary_scope_only": True,
    "runtime_verified": False,
    "flow_completed": False,
    "cumulative_milestone_completed": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "mid_combat_autosave_added": False,
    "speed_or_cost_gate_used": False,
}

_CS_FORTEST_DECL_RE = re.compile(
    r"\bpublic\s+(?:override\s+|virtual\s+|static\s+)?[A-Za-z0-9_<>.,:?\[\]\s]+\b[A-Za-z0-9_]*ForTest(?:\s*<[^>\n]+>)?\s*\("
)
_CS_FORTEST_CALL_RE = re.compile(r"\b[A-Za-z0-9_]+ForTest\s*(?:<[^>\n]+>\s*)?\(")
_CS_FORTEST_STRING_DISPATCH_RE = re.compile(
    r"""(?:\.\s*Call(?:Deferred)?|\bHasMethod)\s*\(\s*["'][^"'\n]*ForTest["']|["'][A-Za-z0-9_]+ForTest["']"""
)
_CS_FORTEST_DELEGATE_REF_RE = re.compile(r"\b[A-Za-z0-9_]+ForTest\b")
_MAIN_MENU_LEGACY_FORTEST_FIELDS: frozenset[str] = frozenset({
    "_quitIntentReachedForTest",
    "_hasQuitRequestCallbackForTest",
    "_quitRequestCallbackForTest",
    "_lastDialogFocusPreferenceForTest",
})
_CS_SKIP_ATTR_RE = re.compile(r"\[\s*(?:Fact|Theory)\s*\([^\]]*\bSkip\s*=", re.IGNORECASE | re.DOTALL)
_MID_COMBAT_SAVE_RE = re.compile(
    r"\b(?:combat_mid_turn|mid_combat_autosave|combat_turn_save|combat_mid_save|SaveMidCombat)\b",
    re.IGNORECASE,
)


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _strip_cs_comments_safe(text: str) -> str:
    """Strip C# // and /* */ comments while preserving string literals like user:// paths."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_dq = False
    in_sq = False
    verbatim = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_dq:
            out.append(ch)
            if verbatim:
                if ch == '"' and nxt == '"':
                    out.append(nxt)
                    i += 2
                    continue
                if ch == '"':
                    in_dq = False
                    verbatim = False
            else:
                if ch == "\\" and i + 1 < n:
                    out.append(nxt)
                    i += 2
                    continue
                if ch == '"':
                    in_dq = False
            i += 1
            continue
        if in_sq:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_sq = False
            i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i = min(n, i + 2)
            continue
        if ch == "@" and nxt == '"':
            in_dq = True
            verbatim = True
            out.append('@"')
            i += 2
            continue
        if ch == '"':
            in_dq = True
            verbatim = False
            out.append(ch)
            i += 1
            continue
        if ch == "'":
            in_sq = True
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_cs_fortest_methods(clean_text: str) -> str:
    """Remove balanced public *ForTest(...) method declarations from comment-stripped C#."""
    result = clean_text
    while True:
        match = _CS_FORTEST_DECL_RE.search(result)
        if not match:
            break
        body = reward_adapter._extract_cs_method_body(result[match.start() :], match.group(0))
        if not body:
            break
        result = result[: match.start()] + result[match.start() + len(body) :]
    return result


def _find_cs_production_forbidden_hits(
    clean_text: str,
    *,
    allow_fortest_decls: bool,
    allowed_legacy_fields: frozenset[str] = frozenset(),
) -> list[str]:
    region = _strip_cs_fortest_methods(clean_text) if allow_fortest_decls else clean_text
    hits: list[str] = []
    for pattern in (_CS_FORTEST_CALL_RE, _CS_FORTEST_STRING_DISPATCH_RE):
        for match in pattern.finditer(region):
            sym = match.group(0).rstrip("(").strip().strip("\"'")
            if sym and sym not in hits:
                hits.append(sym)
    for match in _CS_FORTEST_DELEGATE_REF_RE.finditer(region):
        sym = match.group(0).strip()
        if allow_fortest_decls and sym in allowed_legacy_fields:
            continue
        if sym and sym not in hits:
            hits.append(sym)
    if not allow_fortest_decls:
        for match in reward_adapter._CS_FOR_TEST_ANY_RE.finditer(region):
            sym = match.group(0).strip().strip("\"'")
            if sym and sym not in hits:
                hits.append(sym)
    if "_reward_selection_state_by_context" in region:
        hits.append("_reward_selection_state_by_context")
    return hits


def _inspect_xunit_suite(
    root: Path,
    rel: str,
    *,
    min_facts: int,
    strict_naming: bool,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    src = reward_core._safe_read_text(root, rel, diagnostics)
    if src is None:
        return {"path": rel, "exists": False, "fact_count": 0, "ok": False}
    clean = _strip_cs_comments_safe(src)
    skip_match = _CS_SKIP_ATTR_RE.search(clean)
    if skip_match:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, "zero Skip attributes on xUnit facts", skip_match.group(0)[:120], rel))
    facts = reward_core._FACT_METHOD_RE.findall(clean)
    naming_violations = [m for m in facts if strict_naming and not reward_core._STRICT_SHOULD_WHEN_RE.fullmatch(m)]
    if len(facts) < min_facts:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, f">= {min_facts} [Fact] methods", len(facts), rel))
    if naming_violations:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, "strict ShouldDoX_WhenY [Fact] names", naming_violations, rel))
    ok = (len(facts) >= min_facts) and not naming_violations and skip_match is None
    return {
        "path": rel,
        "exists": True,
        "fact_count": len(facts),
        "naming_violations": naming_violations,
        "ok": ok,
    }


def _validate_optional_report_path(
    root: Path,
    rel: Any,
    name: str,
    *,
    allowed_suffixes: tuple[str, ...],
) -> tuple[str, Path]:
    if type(rel) is not str or not rel.strip() or rel != rel.strip():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.PATH,
            name,
            f"nonempty repository-relative logs/**/*{allowed_suffixes} path",
            rel,
            None,
        ))
    norm = rel.replace("\\", "/")
    if not (norm.startswith("logs/") and norm.endswith(allowed_suffixes)):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            name,
            f"repository-relative logs/**/*{allowed_suffixes} path",
            rel,
            None,
        ))
    target = reward_core._safe_path(root, norm, allow_logs=True)
    if not target.is_file():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            norm,
            "existing report file under logs/**",
            "missing",
            norm,
        ))
    return norm, target


def _local_tag(el: ET.Element) -> str:
    return el.tag.split("}")[-1]


def _suite_name_matches(candidate: str, required_suite_name: str) -> bool:
    token = candidate.strip()
    if not token:
        return False
    if token == required_suite_name:
        return True
    if (
        token.endswith(f".{required_suite_name}")
        or token.startswith(f"{required_suite_name}.")
        or token.startswith(f"{required_suite_name}::")
    ):
        return True
    if f".{required_suite_name}." in token or f"::{required_suite_name}::" in token:
        return True
    return False


def _collect_json_strings(obj: Any, out: list[str]) -> None:
    if type(obj) is str:
        text = obj.strip()
        if text:
            out.append(text)
    elif isinstance(obj, dict):
        for val in obj.values():
            _collect_json_strings(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_json_strings(item, out)


def _parse_optional_test_report(
    root: Path,
    rel: str,
    name: str,
    *,
    allowed_suffixes: tuple[str, ...],
    required_suite_name: str | None,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    norm, target = _validate_optional_report_path(root, rel, name, allowed_suffixes=allowed_suffixes)
    if norm.endswith((".xml", ".trx")):
        try:
            raw_xml = target.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeDecodeError) as exc:
            diagnostics.append(_diag(codec.ReasonCode.PARSE_ERROR, codec.Stage.CONTENT, norm, "readable UTF-8 XML/TRX test report", str(exc)[:200], norm))
            return {"supplied": True, "path": norm, "status": "blocked"}
        if reward_adapter._XML_FORBIDDEN_ENTITY_RE.search(raw_xml):
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, norm, "XML without <!DOCTYPE or <!ENTITY declarations", "forbidden_xml_dtd_or_entity", norm))
            return {"supplied": True, "path": norm, "status": "blocked"}
        try:
            tree_root = ET.fromstring(raw_xml)
        except ET.ParseError as exc:
            diagnostics.append(_diag(codec.ReasonCode.PARSE_ERROR, codec.Stage.CONTENT, norm, "valid XML/TRX test report", str(exc)[:200], norm))
            return {"supplied": True, "path": norm, "status": "blocked"}

        root_tag = _local_tag(tree_root)
        total_tests = 0
        total_failures = 0
        total_errors = 0
        total_skipped = 0
        executed_suites: set[str] = set()
        counts_valid = False

        if root_tag in {"testsuite", "testsuites"}:
            all_suites = (
                [tree_root] + [el for el in tree_root.findall(".//*") if _local_tag(el) == "testsuite"]
                if root_tag == "testsuite"
                else [el for el in tree_root.findall(".//*") if _local_tag(el) == "testsuite"]
            )
            leaf_suites = [
                ts for ts in all_suites
                if not any(_local_tag(desc) == "testsuite" for desc in ts.findall(".//*"))
            ]
            all_testcases = [el for el in tree_root.findall(".//*") if _local_tag(el) == "testcase"]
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
                    child_tags = {_local_tag(ch) for ch in list(tc)}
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
        elif root_tag == "TestRun":
            counters = next((el for el in tree_root.findall(".//*") if _local_tag(el) == "Counters"), None)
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
                if _local_tag(unit_el) == "UnitTest":
                    uid = str(unit_el.attrib.get("id") or "").strip()
                    if uid:
                        tm = next((ch for ch in unit_el.findall(".//*") if _local_tag(ch) == "TestMethod"), None)
                        if tm is not None:
                            cname = str(tm.attrib.get("className") or "").strip()
                            if cname:
                                test_def_classes[uid] = cname
            for res_el in tree_root.findall(".//*"):
                if _local_tag(res_el) == "UnitTestResult":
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

        suite_ok = required_suite_name is None or any(
            _suite_name_matches(candidate, required_suite_name) for candidate in executed_suites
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
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, norm, "valid report with tests>0, failures=0, errors=0, skipped=0, and required suite present", info, norm))
        return info

    parsed = reward_core._safe_read_json(root, norm, diagnostics, allow_logs=True)
    if not isinstance(parsed, dict):
        return {"supplied": True, "path": norm, "status": "blocked"}
    if "ui_evidence" in parsed:
        raw_recs = parsed.get("ui_evidence")
        recs = raw_recs if isinstance(raw_recs, list) and raw_recs and all(isinstance(r, dict) for r in raw_recs) else []
    else:
        recs = [parsed]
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

    all_json_strings: list[str] = []
    _collect_json_strings(parsed, all_json_strings)
    suite_token_re = (
        re.compile(rf"(?<![A-Za-z0-9_]){re.escape(required_suite_name)}(?![A-Za-z0-9_])")
        if required_suite_name is not None
        else None
    )
    suite_ok = required_suite_name is None or any(
        _suite_name_matches(candidate, required_suite_name) for candidate in seen_suites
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
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, norm, "strict non-negative integer tests>0, failures=0, errors=0, skipped=0, passed==tests if present, and required suite present", info, norm))
    return info


def _verify_ac1(
    root: Path,
    plan_id: str,
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, str]]:
    start_len = len(diagnostics)
    sources: dict[str, str] = {}

    origins = reward_core._safe_read_json(root, "docs/planning/b-route/task-origins.v1.json", diagnostics)
    reward_core._safe_read_json(root, "docs/planning/b-route/catalog.v1.json", diagnostics)
    reward_core._safe_read_json(root, "docs/planning/b-route/policy.v1.json", diagnostics)
    reward_core._safe_read_json(root, f"docs/planning/b-route/plans/{plan_id}/1.json", diagnostics)
    reward_core._safe_read_json(root, f"docs/planning/b-route/bindings/{plan_id}/3.json", diagnostics)

    origins_by_id: dict[int, dict[str, Any]] = {}
    if isinstance(origins, dict):
        for rec in origins.get("tasks") or []:
            if isinstance(rec, dict) and isinstance(rec.get("task_id"), int):
                origins_by_id[rec["task_id"]] = rec
    verified_task_origins: list[int] = []
    for tid in (EXPECTED_PRODUCER_TASK_ID, EXPECTED_CONSUMER_TASK_ID):
        rec = origins_by_id.get(tid)
        plan_refs = [r.get("entity_id") for r in (rec.get("plan_refs") or []) if isinstance(r, dict)] if isinstance(rec, dict) else []
        bind_revs = [r.get("revision") for r in (rec.get("binding_refs") or []) if isinstance(r, dict) and r.get("entity_id") == plan_id] if isinstance(rec, dict) else []
        if isinstance(rec, dict) and plan_id in plan_refs and any(type(rv) is int and rv >= 3 for rv in bind_revs):
            verified_task_origins.append(tid)
        else:
            diagnostics.append(_diag(codec.ReasonCode.MAPPING_MISMATCH, codec.Stage.CONTENT, f"task_{tid}_origin", f"B-route origin with plan {plan_id} and binding rev >= 3", rec, "docs/planning/b-route/task-origins.v1.json"))

    adr_text = reward_core._safe_read_text(root, ADR_0032_PATH, diagnostics)
    adr_ok = bool(adr_text and "ADR-0032" in adr_text)
    if not adr_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, ADR_0032_PATH, "ADR-0032 save/resume determinism authority", "missing_or_empty", ADR_0032_PATH))

    for rel in (
        reward_core.REWARD_STATE_OWNER_PATH,
        reward_core.REWARD_COMMAND_SERVICE_PATH,
        reward_adapter.SESSION_BRIDGE_PATH,
        reward_adapter.THIN_ADAPTER_PATH,
        MAIN_MENU_CS_PATH,
        reward_adapter.MAIN_GD_PATH,
        reward_adapter.REWARD_GD_PATH,
    ):
        txt = reward_core._safe_read_text(root, rel, diagnostics)
        if txt is not None:
            sources[rel] = txt

    owner_clean = _strip_cs_comments_safe(sources.get(reward_core.REWARD_STATE_OWNER_PATH, ""))
    cmd_clean = _strip_cs_comments_safe(sources.get(reward_core.REWARD_COMMAND_SERVICE_PATH, ""))
    bridge_clean = _strip_cs_comments_safe(sources.get(reward_adapter.SESSION_BRIDGE_PATH, ""))
    menu_clean = _strip_cs_comments_safe(sources.get(MAIN_MENU_CS_PATH, ""))
    main_gd_clean = reward_adapter._strip_gd_comments(sources.get(reward_adapter.MAIN_GD_PATH, ""))
    reward_gd_clean = reward_adapter._strip_gd_comments(sources.get(reward_adapter.REWARD_GD_PATH, ""))

    owner_tokens = (
        'LockSavePointPrefix = "reward_lock:"',
        'SettledSavePointPrefix = "reward_settled:"',
        "ValidateAndRestoreContinue",
        "RngStreamType.Run",
        "RngStreamType.Combat",
        "RngStreamType.Event",
        "RngStreamType.Loot",
        "RngStreamType.Offer",
        "IsReEntry: true",
        "AutosaveWritten: null",
    )
    missing_owner = [t for t in owner_tokens if t not in owner_clean]
    if missing_owner or "ADR-0032" not in sources.get(reward_core.REWARD_STATE_OWNER_PATH, ""):
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_core.REWARD_STATE_OWNER_PATH, list(owner_tokens), {"missing": missing_owner}, reward_core.REWARD_STATE_OWNER_PATH))

    if "_stateOwner.ValidateAndRestoreContinue(" not in cmd_clean:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_core.REWARD_COMMAND_SERVICE_PATH, "delegation to _stateOwner.ValidateAndRestoreContinue", "missing_delegation", reward_core.REWARD_COMMAND_SERVICE_PATH))

    bridge_tokens = (
        '"user://autosave_slot.json"',
        "IsGovernedRewardSavePoint",
        "ValidateRewardEnvelopeRoot",
        "ValidateAndRestoreContinue(",
        "RestoreContinueFromSlot",
        "new RewardProductionStateOwner()",
    )
    missing_bridge = [t for t in bridge_tokens if t not in bridge_clean]
    if missing_bridge:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.SESSION_BRIDGE_PATH, list(bridge_tokens), {"missing": missing_bridge}, reward_adapter.SESSION_BRIDGE_PATH))

    menu_tokens = (
        '"user://autosave_slot.json"',
        "RewardProductionSessionBridge.IsGovernedRewardSavePoint",
        "RewardProductionSessionBridge.ValidateRewardEnvelopeRoot",
    )
    missing_menu = [t for t in menu_tokens if t not in menu_clean]
    if missing_menu:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, MAIN_MENU_CS_PATH, list(menu_tokens), {"missing": missing_menu}, MAIN_MENU_CS_PATH))

    main_gd_tokens = (
        '"reward_lock:"',
        '"reward_settled:"',
        '"user://autosave_slot.json"',
        '"RestoreContinueFromSlot"',
        "GetRewardSessionBridge",
    )
    missing_main_gd = [t for t in main_gd_tokens if t not in main_gd_clean]
    if missing_main_gd:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.MAIN_GD_PATH, list(main_gd_tokens), {"missing": missing_main_gd}, reward_adapter.MAIN_GD_PATH))

    if "GetRewardSessionBridge" not in reward_gd_clean or '"BindScene"' not in reward_gd_clean:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.REWARD_GD_PATH, "GetRewardSessionBridge + BindScene adapter rebuild", "missing_wiring", reward_adapter.REWARD_GD_PATH))

    return {
        "ok": len(diagnostics) == start_len,
        "verified_task_origins": verified_task_origins,
        "adr_0032_verified": adr_ok,
        "single_slot_path": "user://autosave_slot.json",
        "continue_wiring_verified": not (missing_owner or missing_bridge or missing_menu or missing_main_gd),
    }, sources


def _verify_ac2(
    sources: dict[str, str],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    owner_clean = _strip_cs_comments_safe(sources.get(reward_core.REWARD_STATE_OWNER_PATH, ""))
    bridge_clean = _strip_cs_comments_safe(sources.get(reward_adapter.SESSION_BRIDGE_PATH, ""))
    adapter_clean = _strip_cs_comments_safe(sources.get(reward_adapter.THIN_ADAPTER_PATH, ""))
    menu_clean = _strip_cs_comments_safe(sources.get(MAIN_MENU_CS_PATH, ""))
    main_gd_raw = sources.get(reward_adapter.MAIN_GD_PATH, "")
    reward_gd_raw = sources.get(reward_adapter.REWARD_GD_PATH, "")

    owner_settled_ok = all(tok in owner_clean for tok in (
        "RewardCommandErrorCodes.AlreadySettled",
        "AlreadyTransitioned: true",
        "TransitionCommitted: false",
        'BossSettlementRoute = "Settlement"',
    ))
    if not owner_settled_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_core.REWARD_STATE_OWNER_PATH, "idempotent settled AlreadySettled + Map/BossSettlementRoute", "missing_settled_idempotency", reward_core.REWARD_STATE_OWNER_PATH))

    restore_body = reward_adapter._extract_cs_method_body(bridge_clean, "public global::Godot.Collections.Dictionary RestoreContinueFromSlot(")
    restore_routing_ok = bool(
        restore_body
        and "BossSettlementRoute" in restore_body
        and "MapRoute" in restore_body
        and "CommandService.Confirm(" not in restore_body
        and "CommandService.Skip(" not in restore_body
        and "WriteBoundaryAutosaveToSlot(" not in restore_body
    )
    if not restore_routing_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.SESSION_BRIDGE_PATH, "RestoreContinueFromSlot routes settled saves to Map/Settlement with 0 duplicate grants/writes", "invalid_or_missing_restore_body", reward_adapter.SESSION_BRIDGE_PATH))

    main_gd_clean = reward_adapter._strip_gd_comments(main_gd_raw)
    main_settled_ok = all(tok in main_gd_clean for tok in ("_handle_reward_continue_resume", "_show_settlement_scene", "MAP_SCENE", "is_boss_encounter"))
    if not main_settled_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.MAIN_GD_PATH, "settled Continue routing to MAP_SCENE or Boss Settlement", "missing_settled_routing", reward_adapter.MAIN_GD_PATH))

    forbidden_hits: dict[str, Any] = {}
    main_gd_hits = reward_adapter._find_gd_production_forbidden_hits(main_gd_raw, allow_snapshot_def=True)
    reward_gd_hits = reward_adapter._find_gd_production_forbidden_hits(reward_gd_raw, allow_snapshot_def=False)
    adapter_hits = _find_cs_production_forbidden_hits(adapter_clean, allow_fortest_decls=False)
    bridge_hits = _find_cs_production_forbidden_hits(bridge_clean, allow_fortest_decls=True)
    menu_hits = _find_cs_production_forbidden_hits(
        menu_clean,
        allow_fortest_decls=True,
        allowed_legacy_fields=_MAIN_MENU_LEGACY_FORTEST_FIELDS,
    )

    for rel, hits in (
        (reward_adapter.MAIN_GD_PATH, main_gd_hits),
        (reward_adapter.REWARD_GD_PATH, reward_gd_hits),
        (reward_adapter.THIN_ADAPTER_PATH, adapter_hits),
        (reward_adapter.SESSION_BRIDGE_PATH, bridge_hits),
        (MAIN_MENU_CS_PATH, menu_hits),
    ):
        if hits:
            forbidden_hits[rel] = hits
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, "zero forbidden *ForTest calls or _reward_selection_state_by_context in production code", hits, rel))

    return {
        "ok": len(diagnostics) == start_len,
        "settled_idempotency_verified": owner_settled_ok and restore_routing_ok and main_settled_ok,
        "production_forbidden_hits": forbidden_hits,
    }


def _verify_ac3(
    root: Path,
    sources: dict[str, str],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    main_gd_clean = reward_adapter._strip_gd_comments(sources.get(reward_adapter.MAIN_GD_PATH, ""))
    menu_clean = _strip_cs_comments_safe(sources.get(MAIN_MENU_CS_PATH, ""))
    bridge_clean = _strip_cs_comments_safe(sources.get(reward_adapter.SESSION_BRIDGE_PATH, ""))
    owner_clean = _strip_cs_comments_safe(sources.get(reward_core.REWARD_STATE_OWNER_PATH, ""))

    combat_resume_ok = (
        'save_point_id.begins_with("combat")' in main_gd_clean
        and "return COMBAT_SCENE" in main_gd_clean
        and 'normalized.StartsWith("combat"' in menu_clean
        and 'owner = "combat"' in menu_clean
    )
    if not combat_resume_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.MAIN_GD_PATH, "combat* initial-state resume preserved to COMBAT_SCENE", "missing_combat_resume_boundary", reward_adapter.MAIN_GD_PATH))

    mid_combat_hits: dict[str, list[str]] = {}
    for rel, cleaned in (
        (reward_adapter.MAIN_GD_PATH, main_gd_clean),
        (MAIN_MENU_CS_PATH, menu_clean),
        (reward_adapter.SESSION_BRIDGE_PATH, bridge_clean),
        (reward_core.REWARD_STATE_OWNER_PATH, owner_clean),
    ):
        found = sorted(set(_MID_COMBAT_SAVE_RE.findall(cleaned)))
        if found:
            mid_combat_hits[rel] = found
            diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, rel, "zero mid-combat autosave points added", found, rel))

    reward_raw_digest = None
    reward_standalone = False
    try:
        raw_scene = reward_core._safe_read_bytes(root, reward_adapter.REWARD_SCENE_PATH)
        reward_raw_digest = codec.raw_digest(raw_scene)
        reward_standalone = '[node name="RewardScene" type="Control"]' in raw_scene.decode("utf-8", errors="strict")
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        diagnostics.append(_diag(reward_core._classify_read_exc(exc), codec.Stage.PATH, reward_adapter.REWARD_SCENE_PATH, "readable standalone Reward.tscn", str(exc)[:200], reward_adapter.REWARD_SCENE_PATH))
    if reward_raw_digest != reward_adapter.REWARD_SCENE_RAW_DIGEST or not reward_standalone:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.REWARD_SCENE_PATH, reward_adapter.REWARD_SCENE_RAW_DIGEST, reward_raw_digest, reward_adapter.REWARD_SCENE_PATH))

    write_body = reward_adapter._extract_cs_method_body(bridge_clean, "private bool WriteBoundaryAutosaveToSlot(")
    atomic_write_ok = bool(
        write_body
        and 'targetPath + ".tmp"' in write_body
        and "Flush(flushToDisk: true)" in write_body
        and ("File.Move(tmpPath, targetPath, overwrite: true)" in write_body or "File.Replace(" in write_body)
        and "TryDeleteFileQuietly(tmpPath)" in write_body
    )
    if not atomic_write_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.SESSION_BRIDGE_PATH, "atomic .tmp write + flush + replace preserving previous valid autosave on failure", "missing_atomic_tmp_write", reward_adapter.SESSION_BRIDGE_PATH))

    return {
        "ok": len(diagnostics) == start_len,
        "combat_initial_boundary_preserved": combat_resume_ok,
        "mid_combat_save_hits": mid_combat_hits,
        "reward_scene_raw_digest": reward_raw_digest,
        "reward_scene_standalone_matches": reward_standalone and reward_raw_digest == reward_adapter.REWARD_SCENE_RAW_DIGEST,
        "atomic_tmp_write_preserved": atomic_write_ok,
    }


def _verify_ac4(
    root: Path,
    sources: dict[str, str],
    xunit_report: str | None,
    gdunit_report: str | None,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    menu_clean = _strip_cs_comments_safe(sources.get(MAIN_MENU_CS_PATH, ""))
    bridge_clean = _strip_cs_comments_safe(sources.get(reward_adapter.SESSION_BRIDGE_PATH, ""))

    eval_body = reward_adapter._extract_cs_method_body(menu_clean, "private ContinueLoadValidationResult EvaluateContinueLoad(")
    menu_fail_closed_ok = bool(
        eval_body
        and "FileAccess.ModeFlags.Read" in eval_body
        and "ModeFlags.Write" not in eval_body
        and "File.Write" not in eval_body
        and '"invalid_integrity"' in eval_body
        and '"migration_failed"' in eval_body
        and "RewardCommandErrorCodes.ValidationFailedSave" in menu_clean
        and '"unsupported_resume_target"' in menu_clean
        and 'normalized.Contains("reward"' in menu_clean
    )
    if not menu_fail_closed_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, MAIN_MENU_CS_PATH, "read-only fail-closed EvaluateContinueLoad + legacy reward unsupported_resume_target compatibility", "missing_fail_closed_guard", MAIN_MENU_CS_PATH))

    val_body = reward_adapter._extract_cs_method_body(bridge_clean, "public static RewardEnvelopeValidationOutcome ValidateRewardEnvelopeRoot(")
    restore_body = reward_adapter._extract_cs_method_body(bridge_clean, "public global::Godot.Collections.Dictionary RestoreContinueFromSlot(")
    session_integrity_ok = bool(
        val_body
        and '"session_context_json"' in val_body
        and '"session_integrity_hash"' in val_body
        and "ComputeSha256Hex(sessionContextJson)" in val_body
        and "sessionContext.ContextId" in val_body
        and "restoredSnapshot.OfferContextId" in val_body
        and "ValidateSessionEntriesAgainstSnapshot(" in val_body
        and "sessionContext" in val_body
        and "restoredSnapshot" in val_body
    )
    bridge_fail_closed_ok = bool(
        val_body
        and restore_body
        and session_integrity_ok
        and "RewardContinueFailureCategory.Corrupt" in val_body
        and "RewardContinueFailureCategory.VersionIncompatible" in val_body
        and "RewardContinueFailureCategory.ValidationFailed" in val_body
        and "File.Write" not in val_body
        and "File.Write" not in restore_body
        and "File.Move" not in restore_body
        and "File.Delete" not in restore_body
    )
    if not bridge_fail_closed_ok:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, reward_adapter.SESSION_BRIDGE_PATH, "fail-closed Corrupt/VersionIncompatible/ValidationFailed validation requiring session_context_json + session_integrity_hash + sessionContext/restoredSnapshot cross-check without mutating autosave_slot.json", {"session_context_cross_check_verified": session_integrity_ok}, reward_adapter.SESSION_BRIDGE_PATH))

    xunit_info: dict[str, Any] = {"supplied": False, "status": "not_supplied", "substitutes_for_runtime": False}
    if xunit_report is not None:
        xunit_info = {
            **_parse_optional_test_report(
                root,
                xunit_report,
                "xunit_report",
                allowed_suffixes=(".trx", ".xml", ".json"),
                required_suite_name=REQUIRED_XUNIT_SUITE_NAME,
                diagnostics=diagnostics,
            ),
            "substitutes_for_runtime": False,
        }

    gdunit_info: dict[str, Any] = {"supplied": False, "status": "not_supplied", "upgrades_top_level_runtime_verified": False}
    if gdunit_report is not None:
        gdunit_info = {
            **_parse_optional_test_report(
                root,
                gdunit_report,
                "gdunit_report",
                allowed_suffixes=(".xml", ".json"),
                required_suite_name=REQUIRED_GDUNIT_SUITE_NAME,
                diagnostics=diagnostics,
            ),
            "upgrades_top_level_runtime_verified": False,
        }

    return {
        "ok": len(diagnostics) == start_len,
        "fail_closed_categories_verified": menu_fail_closed_ok and bridge_fail_closed_ok,
        "session_context_cross_check_verified": session_integrity_ok,
        "legacy_reward_pick_compatibility_preserved": 'normalized.Contains("reward"' in menu_clean and '"unsupported_resume_target"' in menu_clean,
        "evidence_separation": {
            "dotnet_unit": xunit_info,
            "gdunit_engine_input": gdunit_info,
        },
        "runtime_verified": False,
    }


def _verify_ac5(
    root: Path,
    before_knowledge: dict[str, str | None],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)
    new_xunit = _inspect_xunit_suite(root, NEW_XUNIT_SUITE_PATH, min_facts=8, strict_naming=True, diagnostics=diagnostics)
    new_gdunit = reward_adapter._inspect_gdunit_suite(root, NEW_GDUNIT_SUITE_PATH, min_tests=7, diagnostics=diagnostics)
    existing_xunit = [
        _inspect_xunit_suite(root, rel, min_facts=1, strict_naming=False, diagnostics=diagnostics)
        for rel in EXISTING_XUNIT_OFFER_SAVE_SUITES
    ]
    existing_gdunit = [
        reward_adapter._inspect_gdunit_suite(root, rel, min_tests=1, diagnostics=diagnostics)
        for rel in EXISTING_GDUNIT_CONTINUE_SUITES
    ]

    after_knowledge = reward_core._snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_diag(codec.ReasonCode.CONFLICT, codec.Stage.CONTENT, "knowledge_pointers", before_knowledge, after_knowledge, None))

    pending_downstream_obligations = [
        {"id": "story_5_7_windows_dual_path_and_manual_signoff", "story": "5-7", "status": "pending_downstream"},
        {"id": "manual:reward-visual-and-feel-signoff", "task_id": EXPECTED_CONSUMER_TASK_ID, "story": "5-7", "status": "pending_manual_signoff", "owner": "human_qa"},
    ]
    return {
        "ok": len(diagnostics) == start_len,
        "new_xunit_suite": new_xunit,
        "new_gdunit_suite": new_gdunit,
        "existing_xunit_offer_save_suites": existing_xunit,
        "existing_gdunit_continue_suites": existing_gdunit,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "pending_downstream_obligations": pending_downstream_obligations,
    }


def validate_continue_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    return reward_core.validate_core_report_path(root, report_rel)


def write_continue_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    return reward_core.write_core_report(root, report_rel, payload)


def verify_reward_continue_recovery(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    xunit_report: str | None = None,
    gdunit_report: str | None = None,
) -> dict[str, Any]:
    """Execute fast read-only Story 5.6 verification covering AC-1 through AC-5."""
    root_resolved = observability._validate_root(root)
    pl_id = reward_core.validate_id_arg(plan_id, "plan_id")
    diagnostics: list[dict[str, Any]] = []

    before_knowledge = reward_core._snapshot_knowledge_pointers(root_resolved)
    ac1, sources = _verify_ac1(root_resolved, pl_id, diagnostics)
    ac2 = _verify_ac2(sources, diagnostics)
    ac3 = _verify_ac3(root_resolved, sources, diagnostics)
    ac4 = _verify_ac4(root_resolved, sources, xunit_report, gdunit_report, diagnostics)
    ac5 = _verify_ac5(root_resolved, before_knowledge, diagnostics)

    ok = len(diagnostics) == 0
    invariants_out = {"continue_boundary_verified": bool(ok), **INVARIANTS}
    return {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "producer_task_id": EXPECTED_PRODUCER_TASK_ID,
        "consumer_task_id": EXPECTED_CONSUMER_TASK_ID,
        "flow_id": EXPECTED_FLOW_ID,
        "logical_flow_key": EXPECTED_LOGICAL_FLOW_KEY,
        "ac1_reentry_and_continue_locked_offer_determinism": ac1,
        "ac2_settled_idempotency_and_no_parallel_state_authority": ac2,
        "ac3_combat_boundary_and_atomic_write_preservation": ac3,
        "ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation": ac4,
        "ac5_reused_offer_save_tests_and_preserved_5_7_obligations": ac5,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
