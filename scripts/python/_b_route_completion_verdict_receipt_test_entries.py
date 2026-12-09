"""Completion verdict receipt test entries."""

from __future__ import annotations

from typing import Any
import _b_route_completion_verdict_receipt_raw_reports as _receipt_raw_reports


def _reverify_coverage_receipt_entries(_owner, root, run_dir, doc, manifest_tests, rel):
    cov_summary = doc.get("coverage_summary") if isinstance(doc.get("coverage_summary"), dict) else {}
    if _owner._strict_int(cov_summary.get("skipped_count"), field="coverage_summary.skipped_count", entity_id=rel, resume_ref=rel, default=0) > 0:
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            rel,
            {"skipped_count": 0},
            {"skipped_count": cov_summary.get("skipped_count")},
            rel,
        )
    raw_reverified_tests: dict[str, dict[str, Any]] = {}
    failed_tests: list[dict[str, Any]] = []
    skipped_tests: list[dict[str, Any]] = []
    any_step_protocol_fixture = False

    for entry in doc.get("executed_tests") or []:
        if not isinstance(entry, dict):
            raise _owner._err(
                _owner.codec.ReasonCode.INVALID_TYPE,
                _owner.codec.Stage.CONTENT,
                rel,
                "executed_tests object entry",
                type(entry).__name__,
                rel,
            )
        tid = str(entry.get("id") or "")
        kind = str(entry.get("kind") or "").strip().lower()
        status = str(entry.get("status") or "").strip().lower()
        step_auth = str(entry.get("evidence_authenticity") or "").strip().lower()
        if step_auth == "protocol_fixture":
            any_step_protocol_fixture = True

        skipped_cases = _owner._strict_int(entry.get("skipped_cases"), field="skipped_cases", entity_id=tid or rel, resume_ref=rel, default=0)
        failed_cases = _owner._strict_int(entry.get("failed_cases"), field="failed_cases", entity_id=tid or rel, resume_ref=rel, default=0)
        passed_cases = _owner._strict_int(entry.get("passed_cases"), field="passed_cases", entity_id=tid or rel, resume_ref=rel, default=0)

        if skipped_cases > 0:
            skipped_tests.append({"test_id": tid, "skipped_cases": skipped_cases, "receipt": rel})
        if status != "passed" or failed_cases > 0:
            failed_tests.append({
                "test_id": tid,
                "status": status,
                "failed_cases": failed_cases,
                "reason": entry.get("evidence_reason") or status,
                "receipt": rel,
            })
            continue

        if kind in {"dotnet", "gdunit"}:
            _receipt_raw_reports._reverify_automated_receipt_test(_owner,
                root, run_dir, entry, manifest_tests, tid, rel, raw_reverified_tests,
            )
        elif kind == "other_verification":
            _receipt_raw_reports._reverify_other_verification_log(_owner,
                root, run_dir, entry, tid, rel, raw_reverified_tests, failed_tests,
            )
        elif kind == "static-wiring":
            _receipt_raw_reports._reverify_static_wiring_report(_owner, root, run_dir, entry, tid, rel, passed_cases, raw_reverified_tests)
        else:
            raise _owner._err(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                _owner.codec.Stage.CONTENT,
                tid or rel,
                ["dotnet", "gdunit", "other_verification", "static-wiring"],
                kind,
                rel,
            )
    return raw_reverified_tests, failed_tests, skipped_tests, any_step_protocol_fixture
