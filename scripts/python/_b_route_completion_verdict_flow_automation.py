"""Completion verdict flow automation."""

from __future__ import annotations

from typing import Any


def _check_flow_automated_obligations(_owner, scope_doc, fid, passed_tests, failed_tests, manifest_tests, manifest_flow):
    missing_tests: set[str] = set()
    missing_impls: set[str] = set()
    tier_violations: list[dict[str, Any]] = []
    flow_obligations = [
        o for o in (scope_doc.get("obligations") or [])
        if isinstance(o, dict) and fid in (o.get("flow_ids") or []) and o.get("tier") in _owner.vs.CURRENT_TIERS
    ]
    for obl in flow_obligations:
        if obl.get("evidence_level") == "manual" or obl.get("execution_kind") in {"manual", "manual_check"}:
            continue
        sat, miss, tv = _owner._evaluate_obligation_satisfaction(obl, passed_tests, failed_tests, manifest_tests)
        if not sat:
            for m in miss:
                if m.get("reason") == "obligation_unimplemented_or_blocked":
                    missing_impls.add(str(obl.get("obligation_id") or ""))
                    for mt in m.get("missing_targets") or []:
                        missing_impls.add(str(mt))
                if m.get("test_id"):
                    missing_tests.add(str(m["test_id"]))
                for mtid in m.get("test_ids") or []:
                    missing_tests.add(str(mtid))
        tier_violations.extend(tv)

    # Also enforce all manifest test_ids for this Flow with strict tier check
    if manifest_flow is not None:
        for test_id in manifest_flow.get("test_ids") or []:
            entry = passed_tests.get(test_id)
            if entry is None:
                missing_tests.add(str(test_id))
                continue
            mtest = manifest_tests.get(test_id) or {}
            req_tier = _owner._normalize_required_tier(str(mtest.get("kind") or ""), mtest.get("evidence_level"))
            tier_ok, tier_reason = _owner._tier_matches_strict(req_tier, entry)
            if not tier_ok:
                tier_violations.append({
                    "obligation_id": f"manifest:{fid}:{test_id}",
                    "test_id": test_id,
                    "required_tier": req_tier,
                    "actual_tier": _owner._normalize_required_tier(str(entry.get("kind") or ""), entry.get("evidence_level")),
                    "reason": tier_reason,
                })
    return missing_tests, missing_impls, tier_violations, flow_obligations


def _combine_flow_slice_and_manual_evidence(
    _owner, root, fid, scope_doc, chapter7_slice_report, plans, bindings, manifest_doc,
    passed_tests, payload, loaded_receipts, manual_verified_map,
):
    _, ch7_summary, missing_ch7, ch7_manual_items = _owner._verify_chapter7_for_flow(
        root,
        flow_id=fid,
        scope_doc=scope_doc,
        chapter7_slice_report=chapter7_slice_report,
        plans=plans,
        bindings=bindings,
        manifest_doc=manifest_doc,
        strict_report_flow_match=True,
        passed_tests=passed_tests,
    )
    if ch7_summary is not None:
        payload["chapter7_slice"] = ch7_summary

    # Check manual obligations for this Flow
    manual_obs = _owner._collect_manual_obligations_for_scope(scope_doc, loaded_receipts, flow_id=fid)
    required_manual_ids = sorted({m["manual_id"] for m in manual_obs} | set(ch7_manual_items))
    pending_manual_ids = [mid for mid in required_manual_ids if mid not in manual_verified_map]
    return missing_ch7, pending_manual_ids
