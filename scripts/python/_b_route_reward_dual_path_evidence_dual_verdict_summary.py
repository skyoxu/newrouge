"""Dual verdict summary."""

from __future__ import annotations

from typing import Any


def _verify_dual_receipt_verdicts(
    _owner, start_len, diagnostics, scope_tiers_found, seen_snaps, loaded_receipts,
):
    if len(loaded_receipts) >= 2:
        # When Run 1 + Run 2 receipts are supplied together, require >= 1 reused test
        # on a reuse receipt preserving original_executed_at matching Run 1!
        fresh_ts_by_test: dict[str, set[str]] = {}
        for _rec_rel, rec_doc in loaded_receipts:
            for t in rec_doc.get("executed_tests") or []:
                if isinstance(t, dict) and t.get("reused") is not True and _owner._is_nonempty_str(t.get("id")) and _owner._is_nonempty_str(t.get("original_executed_at")):
                    fresh_ts_by_test.setdefault(str(t["id"]), set()).add(str(t["original_executed_at"]))
        reuse_receipt_verified = False
        reused_ts_mismatches: list[dict[str, _owner.Any]] = []
        for rec_rel, rec_doc in loaded_receipts:
            rs = rec_doc.get("reuse_summary") if isinstance(rec_doc.get("reuse_summary"), dict) else {}
            r_cnt = rs.get("reused_test_count")
            reused_entries = [
                t for t in (rec_doc.get("executed_tests") or [])
                if isinstance(t, dict) and t.get("reused") is True
            ]
            if type(r_cnt) is int and r_cnt >= 1 and len(reused_entries) >= 1:
                all_ts_matched = True
                for rt in reused_entries:
                    rt_id = str(rt.get("id") or "")
                    rt_ts = str(rt.get("original_executed_at") or "")
                    expected_ts = fresh_ts_by_test.get(rt_id, set())
                    if not rt_ts or (expected_ts and rt_ts not in expected_ts) or not expected_ts:
                        all_ts_matched = False
                        reused_ts_mismatches.append({
                            "receipt": rec_rel,
                            "test_id": rt_id,
                            "reused_original_executed_at": rt_ts,
                            "run1_original_executed_at": sorted(expected_ts),
                        })
                if all_ts_matched:
                    reuse_receipt_verified = True
        if not reuse_receipt_verified or reused_ts_mismatches:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "receipts:test_reuse",
                "when >=2 receipts are supplied, reuse receipt must have reused_test_count >= 1 with original_executed_at matching Run 1",
                {"reuse_receipt_verified": reuse_receipt_verified, "timestamp_mismatches": reused_ts_mismatches},
                loaded_receipts[-1][0],
            ))

    return {
        "ok": len(diagnostics) == start_len,
        "scope_tiers_verified": sorted(scope_tiers_found),
        "receipts_snapshot_digests": seen_snaps,
        "cumulative_full_mvg_completed": False,
    }
