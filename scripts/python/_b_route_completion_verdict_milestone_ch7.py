"""Completion verdict milestone ch7."""

from __future__ import annotations

from typing import Any


def _observe_cumulative_chapter7_evidence(
    _owner, manifest_flow_ids, in_scope_flow_ids, out_of_scope_flow_ids, root, scope_doc,
    chapter7_slice_report, plans, bindings, manifest_doc, passed_tests, payload,
):
    missing_ch7: list[str] = []
    ch7_manual_by_flow: dict[str, list[str]] = {}
    ch7_failed_flows: set[str] = set()
    ch7_summaries: dict[str, dict[str, Any]] = {}
    all_checked_flow_ids = sorted((manifest_flow_ids | in_scope_flow_ids) - out_of_scope_flow_ids)
    for fid in all_checked_flow_ids:
        c7_ok, c7_sum, f_ch7_miss, f_ch7_man = _owner._verify_chapter7_for_flow(
            root,
            flow_id=fid,
            scope_doc=scope_doc,
            chapter7_slice_report=chapter7_slice_report,
            plans=plans,
            bindings=bindings,
            manifest_doc=manifest_doc,
            strict_report_flow_match=False,
            passed_tests=passed_tests,
        )
        if c7_sum is not None:
            ch7_summaries[fid] = c7_sum
        if f_ch7_man:
            ch7_manual_by_flow[fid] = f_ch7_man
        if not c7_ok:
            ch7_failed_flows.add(fid)
            missing_ch7.extend(f_ch7_miss)
    if ch7_summaries:
        payload["chapter7_slice"] = ch7_summaries if len(ch7_summaries) > 1 else next(iter(ch7_summaries.values()))
    return missing_ch7, ch7_manual_by_flow, ch7_failed_flows


def _merge_milestone_manual_acceptance(
    _owner, scope_doc, loaded_receipts, ch7_manual_by_flow, handoff_doc, passed_tests,
    missing_tests, manifest_doc, failed_current_flows, failed_existing_flows, manual_verified_map,
):
    manual_obs = _owner._collect_manual_obligations_for_scope(scope_doc, loaded_receipts, flow_id=None)
    all_required_manual_ids = {m["manual_id"] for m in manual_obs}
    for f_mans in ch7_manual_by_flow.values():
        all_required_manual_ids.update(f_mans)

    # Verify milestone handoff required_regressions, planned_tests, and manual_obligations against reverified evidence
    if isinstance(handoff_doc, dict):
        for ht_key in ("required_regressions", "planned_tests"):
            for req_test in handoff_doc.get(ht_key) or []:
                rt = str(req_test).strip()
                if rt and rt not in passed_tests:
                    missing_tests.add(rt)
                    for mf in manifest_doc.get("flows") or []:
                        if isinstance(mf, dict) and rt in (mf.get("test_ids") or []):
                            if ht_key == "required_regressions":
                                failed_existing_flows.add(str(mf["id"]))
                            else:
                                failed_current_flows.add(str(mf["id"]))
        for hm in handoff_doc.get("manual_obligations") or []:
            hmid = str(hm).strip()
            if hmid:
                all_required_manual_ids.add(hmid)

    pending_manual_ids = sorted(mid for mid in all_required_manual_ids if mid not in manual_verified_map)
    return pending_manual_ids
