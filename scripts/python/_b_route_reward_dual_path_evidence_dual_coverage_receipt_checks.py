"""Dual coverage receipt checks."""

from __future__ import annotations

from _b_route_reward_dual_path_evidence_dual_receipt_environment import _verify_receipt_runtime_and_tests
from _b_route_reward_dual_path_evidence_dual_receipt_test_inputs import _verify_dual_receipt_test_entry
from _b_route_reward_dual_path_evidence_dual_receipt_test_reports import _reverify_dual_receipt_test_reports
from _b_route_reward_dual_path_evidence_dual_receipt_test_reports import _verify_dual_runtime_challenges


def _verify_loaded_dual_coverage_receipts(
    _owner, diagnostics, root, receipt_runtime_checks, raw_report_reverified_count,
    total_engine_input_tests, challenge_verified_in_receipt, loaded_receipts,
):
    for rec_rel, rec_doc in loaded_receipts:
        rec_dir_rel, r_pf, r_rt, exec_tests = _verify_receipt_runtime_and_tests(
            _owner, diagnostics, rec_rel, rec_doc,
        )

        engine_input_tests = 0
        for idx_t, test_entry in enumerate(exec_tests):
            section_continues, engine_input_tests, total_engine_input_tests, tid, rpaths = _verify_dual_receipt_test_entry(
                _owner, diagnostics, total_engine_input_tests, rec_rel, engine_input_tests, idx_t,
                test_entry,
            )
            if section_continues:
                continue
            raw_report_reverified_count = _reverify_dual_receipt_test_reports(
                _owner, diagnostics, root, raw_report_reverified_count, rec_rel, rec_dir_rel, test_entry,
                tid, rpaths,
            )

        challenge_verified_in_receipt = _verify_dual_runtime_challenges(
            _owner, diagnostics, receipt_runtime_checks, challenge_verified_in_receipt, rec_rel, rec_doc,
            r_pf, r_rt, engine_input_tests,
        )
    return raw_report_reverified_count, total_engine_input_tests, challenge_verified_in_receipt
