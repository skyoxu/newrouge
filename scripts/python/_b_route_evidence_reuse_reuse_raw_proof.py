"""Evidence reuse reuse raw proof."""

from __future__ import annotations


def _revalidate_prior_test_reports(
    _owner, root, prior_run_dir, matched_entry, prior_receipt, prior_summary, cand_label, kind,
    cur_sem, expected_selector, min_tests, _reject,
):
    prior_auth_val = str(
        matched_entry.get("evidence_authenticity")
        or (prior_receipt.get("environment") or {}).get("evidence_authenticity")
        or "protocol_fixture"
    )
    if prior_auth_val == "protocol_fixture" and not cur_sem.get("protocol_fixture_only", True):
        _reject(cand_label, "evidence_authenticity_mismatch", "Protocol fixture result cannot satisfy real binary run")
        return None

    # 5. Re-verify raw .trx / results.xml report files from disk!
    raw_ok, raw_ev, raw_reason = _owner._reverify_raw_reports(
        root,
        prior_run_dir,
        matched_entry,
        kind=kind,
        expected=expected_selector,
        min_tests=min_tests,
    )
    if not raw_ok:
        _reject(cand_label, "corrupt_or_invalid_raw_report", raw_reason)
        return None

    # 6. Preserve original_executed_at timestamp (NEVER refresh to now()).
    original_ts = _owner._extract_original_timestamp(root, matched_entry, prior_receipt, prior_summary)
    if not original_ts:
        _reject(cand_label, "missing_original_timestamp", "Prior evidence lacks verifiable original_executed_at timestamp")
        return None
    return (raw_ev, original_ts)
