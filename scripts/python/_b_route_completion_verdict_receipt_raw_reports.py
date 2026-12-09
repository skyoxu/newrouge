"""Completion verdict receipt raw reports."""

from __future__ import annotations


def _reverify_automated_receipt_test(_owner, root, run_dir, entry, manifest_tests, tid, rel, raw_reverified_tests):
    r_kind, expected_name, min_tests = _owner._resolve_receipt_entry_spec(entry, manifest_tests)
    ok_raw, recheck, reason = _owner.evidence_reuse._reverify_raw_reports(
        root,
        run_dir,
        entry,
        kind=r_kind,
        expected=expected_name,
        min_tests=min_tests,
    )
    if not ok_raw:
        raise _owner._err(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            tid or rel,
            f"passing non-empty raw {r_kind} report for {expected_name} (min_tests={min_tests})",
            {"reason": reason, "recheck": recheck},
            rel,
        )
    if _owner._strict_int(recheck.get("skipped"), field="recheck.skipped", entity_id=tid or rel, resume_ref=rel, default=0) > 0:
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            tid or rel,
            {"skipped": 0},
            {"skipped": recheck.get("skipped")},
            rel,
        )
    if _owner._strict_int(recheck.get("tests"), field="recheck.tests", entity_id=tid or rel, resume_ref=rel, default=0) < min_tests:
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            tid or rel,
            {"min_tests": min_tests},
            {"tests": recheck.get("tests")},
            rel,
        )
    raw_reverified_tests[tid] = {**entry, "_raw_recheck": recheck, "_receipt_path": rel}


def _reverify_other_verification_log(_owner, root, run_dir, entry, tid, rel, raw_reverified_tests, failed_tests):
    ec = _owner._strict_int(entry.get("exit_code"), field="exit_code", entity_id=tid or rel, resume_ref=rel, default=1)
    if ec != 0:
        failed_tests.append({"test_id": tid, "status": "failed", "reason": "nonzero_exit_code", "receipt": rel})
        return
    log_file = _owner._resolve_contained_run_file(
        root,
        run_dir,
        entry.get("log_path"),
        label="other_verification.log_path",
        entity_id=tid or rel,
        resume_ref=rel,
    )
    if not log_file.read_text(encoding="utf-8", errors="replace").strip():
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            tid or rel,
            "nonempty other_verification log output",
            str(entry.get("log_path")),
            rel,
        )
    raw_reverified_tests[tid] = {**entry, "_receipt_path": rel}


def _reverify_static_wiring_report(_owner, root, run_dir, entry, tid, rel, passed_cases, raw_reverified_tests):
    raw_rps = entry.get("report_paths")
    sw_raw_ref = (
        raw_rps[0]
        if isinstance(raw_rps, list) and raw_rps
        else entry.get("log_path")
    )
    sw_file = _owner._resolve_contained_run_file(
        root,
        run_dir,
        sw_raw_ref,
        label="static-wiring.report.json",
        entity_id=tid or rel,
        resume_ref=rel,
    )
    sw_doc = _owner.codec.strict_json_loads(sw_file.read_bytes())
    if not isinstance(sw_doc, dict) or sw_doc.get("wiring_static_ok") is not True:
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            tid or rel,
            {"wiring_static_ok": True},
            sw_doc.get("wiring_static_ok") if isinstance(sw_doc, dict) else type(sw_doc).__name__,
            rel,
        )
    if passed_cases < 1 and not sw_doc.get("scenes_inspected") and not sw_doc.get("adapters_inspected"):
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            tid or rel,
            "nonempty static-wiring inspection",
            {"passed_cases": passed_cases},
            rel,
        )
    raw_reverified_tests[tid] = {**entry, "_static_wiring_report": sw_doc, "_receipt_path": rel}
