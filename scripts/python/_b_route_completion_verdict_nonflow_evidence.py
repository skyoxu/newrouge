"""Completion verdict nonflow evidence."""

from __future__ import annotations


def _observe_non_flow_regression_obligations(
    _owner, scope_doc, passed_tests, failed_tests, manifest_tests, loaded_receipts,
    manual_verified_map, payload, tier_violations, missing_tests, missing_impls,
    missing_rationale,
):
    impacted_flow_obs = [
        o for o in (scope_doc.get("obligations") or [])
        if isinstance(o, dict)
        and o.get("tier") in _owner.vs.CURRENT_TIERS
        and o.get("flow_ids")
        and o.get("evidence_level") not in {"manual", "other-verification"}
        and o.get("execution_kind") not in {"manual", "manual_check", "other_verification"}
    ]
    failed_impacted_flows: set[str] = set()
    for obl in impacted_flow_obs:
        sat, miss, tv = _owner._evaluate_obligation_satisfaction(obl, passed_tests, failed_tests, manifest_tests)
        if not sat or tv:
            for fid in obl.get("flow_ids") or []:
                failed_impacted_flows.add(str(fid))
            for m in miss:
                if m.get("test_id"):
                    missing_tests.add(str(m["test_id"]))
                for mtid in m.get("test_ids") or []:
                    missing_tests.add(str(mtid))
            tier_violations.extend(tv)

    # Check applicable manual obligations for non_flow scope
    manual_obs = _owner._collect_manual_obligations_for_scope(scope_doc, loaded_receipts, flow_id=None)
    pending_manual_ids = sorted({m["manual_id"] for m in manual_obs if m["manual_id"] not in manual_verified_map})

    payload["failed_existing_flows"] = sorted(failed_impacted_flows)
    payload["evidence_tier_violations"] = tier_violations
    payload["missing_flow_obligations"] = {
        "missing_tasks": [],
        "missing_tests": sorted(missing_tests),
        "missing_implementations": sorted(missing_impls) + [f"rationale:{r}" for r in sorted(set(missing_rationale))],
        "missing_chapter7_slices": [],
        "pending_manual_obligations": pending_manual_ids,
    }
    return impacted_flow_obs, failed_impacted_flows, pending_manual_ids
