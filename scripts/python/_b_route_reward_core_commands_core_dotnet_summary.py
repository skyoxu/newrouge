"""Core dotnet summary."""

from __future__ import annotations

from typing import Any


def _verify_core_dotnet_summary(
    _owner, start_len, diagnostics, root, fact_methods, naming_violations, missing_preserved_tests,
    dotnet_summary_rel,
):
    dotnet_summary_info: dict[str, _owner.Any] | None = None
    if dotnet_summary_rel is not None:
        norm_rel = _owner._validate_logs_input_path(root, dotnet_summary_rel, "dotnet_summary")
        summary_doc = _owner._safe_read_json(root, norm_rel, diagnostics, allow_logs=True)
        if isinstance(summary_doc, dict):
            exit_code = summary_doc.get("exit_code")
            failed = summary_doc.get("failed")
            skipped = summary_doc.get("skipped")
            passed = summary_doc.get("passed")
            summary_ok = (
                type(exit_code) is int and exit_code == 0
                and type(failed) is int and failed == 0
                and type(skipped) is int and skipped == 0
                and type(passed) is int and passed >= 14
            )
            dotnet_summary_info = {
                "path": norm_rel,
                "ok": summary_ok,
                "exit_code": exit_code,
                "passed": passed,
                "failed": failed,
                "skipped": skipped,
            }
            if not summary_ok:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    norm_rel,
                    {"exit_code": 0, "failed": 0, "skipped": 0, "passed_min": 14},
                    dotnet_summary_info,
                    norm_rel,
                ))

    return {
        "ok": len(diagnostics) == start_len,
        "new_test_file": _owner.REWARD_CORE_TESTS_PATH,
        "fact_count": len(fact_methods),
        "strict_naming_violations": naming_violations,
        "preserved_stable_tests_count": len(_owner.PRESERVED_STABLE_TESTS) - len(missing_preserved_tests),
        "missing_preserved_tests": missing_preserved_tests,
        "dotnet_summary": dotnet_summary_info,
    }
