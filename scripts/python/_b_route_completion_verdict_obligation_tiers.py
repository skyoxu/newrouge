"""Completion verdict obligation tiers."""

from __future__ import annotations

from typing import Any


def _check_obligation_test_tiers(
    _owner, test_ids, failed_ids, passed_tests, manifest_tests, oid, tier, ev_level, missing,
    tier_violations, obl,
):
    for tid in test_ids:
        if tid in failed_ids:
            missing.append({
                "obligation_id": oid,
                "tier": tier,
                "test_id": tid,
                "reason": "test_failed",
                "flow_ids": list(obl.get("flow_ids") or []),
                "task_ids": list(obl.get("task_ids") or []),
            })
            continue
        entry = passed_tests.get(tid)
        if entry is None:
            missing.append({
                "obligation_id": oid,
                "tier": tier,
                "test_id": tid,
                "reason": "test_not_executed_or_missing_evidence",
                "flow_ids": list(obl.get("flow_ids") or []),
                "task_ids": list(obl.get("task_ids") or []),
            })
            continue
        mtest = manifest_tests.get(tid) or {}
        req_tier = _owner._normalize_required_tier(
            str(mtest.get("kind") or entry.get("kind") or ""),
            mtest.get("evidence_level") or ev_level,
        )
        tier_ok, tier_reason = _owner._tier_matches_strict(req_tier, entry)
        if not tier_ok:
            tier_violations.append({
                "obligation_id": oid,
                "test_id": tid,
                "required_tier": req_tier,
                "actual_tier": _owner._normalize_required_tier(str(entry.get("kind") or ""), entry.get("evidence_level")),
                "reason": tier_reason,
            })
    return not missing and not tier_violations, missing, tier_violations


def _collect_manual_obligations_for_scope(
    _owner, scope: dict[str, Any] | None, loaded_receipts: list[dict[str, Any]], *,
    flow_id: str | None,
) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    if isinstance(scope, dict):
        plan_view = scope.get("execution_plan") or {}
        for item in plan_view.get("manual_obligations") or []:
            if not isinstance(item, dict):
                continue
            fids = [str(f) for f in (item.get("flow_ids") or []) if isinstance(f, str)]
            if flow_id is not None and flow_id not in fids:
                continue
            if item.get("tier") == "out_of_scope_future":
                continue
            mid = str(item.get("manual_id") or item.get("obligation_id") or "").strip()
            if mid:
                seen[mid] = {
                    "manual_id": mid,
                    "obligation_id": item.get("obligation_id"),
                    "flow_ids": fids,
                    "tier": item.get("tier"),
                    "check": item.get("check") or item.get("description") or mid,
                }
        for obl in scope.get("obligations") or []:
            if not isinstance(obl, dict):
                continue
            if obl.get("tier") not in _owner.vs.CURRENT_TIERS:
                continue
            if obl.get("evidence_level") != "manual" and obl.get("execution_kind") not in {"manual", "manual_check"}:
                continue
            fids = [str(f) for f in (obl.get("flow_ids") or []) if isinstance(f, str)]
            if flow_id is not None and flow_id not in fids:
                continue
            mid = str(obl.get("obligation_id") or "").strip()
            if mid and mid not in seen:
                seen[mid] = {
                    "manual_id": mid,
                    "obligation_id": mid,
                    "flow_ids": fids,
                    "tier": obl.get("tier"),
                    "check": mid,
                }
    for rec in loaded_receipts:
        for item in rec.get("manual_obligations") or []:
            if not isinstance(item, dict):
                continue
            fids = [str(f) for f in (item.get("flow_ids") or []) if isinstance(f, str)]
            if flow_id is not None and fids and flow_id not in fids:
                continue
            if item.get("tier") == "out_of_scope_future":
                continue
            mid = str(item.get("manual_id") or item.get("obligation_id") or "").strip()
            if mid and mid not in seen:
                seen[mid] = {
                    "manual_id": mid,
                    "obligation_id": item.get("obligation_id"),
                    "flow_ids": fids,
                    "tier": item.get("tier"),
                    "check": item.get("check") or mid,
                }
    return [seen[k] for k in sorted(seen)]


def _merge_receipt_tests(_owner, loaded_receipts: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    passed_tests: dict[str, dict[str, Any]] = {}
    failed_tests: list[dict[str, Any]] = []
    skipped_tests: list[dict[str, Any]] = []
    not_run_blocking: list[dict[str, Any]] = []
    for rec in loaded_receipts:
        for tid, entry in rec["reverified_tests"].items():
            passed_tests[tid] = entry
        failed_tests.extend(rec["failed_tests"])
        skipped_tests.extend(rec["skipped_tests"])
        for nr in rec["not_run"]:
            if isinstance(nr, dict) and nr.get("blocking_current_delivery"):
                not_run_blocking.append(nr)
    return passed_tests, failed_tests, skipped_tests, not_run_blocking


def _evaluate_obligation_satisfaction(
    _owner, obl: dict[str, Any], passed_tests: dict[str, dict[str, Any]],
    failed_tests: list[dict[str, Any]], manifest_tests: dict[str, dict[str, Any]],
) -> tuple[bool, list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (satisfied, missing_items, tier_violations) for a single current-tier obligation."""
    oid = str(obl.get("obligation_id") or "")
    status = str(obl.get("status") or "").strip().lower()
    tier = str(obl.get("tier") or "")
    ev_level = str(obl.get("evidence_level") or "")
    test_ids = [str(t) for t in (obl.get("test_ids") or []) if isinstance(t, str) and t.strip()]
    ov_refs = [str(r) for r in (obl.get("other_verification_refs") or []) if isinstance(r, str) and r.strip()]
    missing_targets = [str(m) for m in (obl.get("missing_targets") or []) if isinstance(m, str) and m.strip()]

    missing: list[dict[str, Any]] = []
    tier_violations: list[dict[str, Any]] = []

    if status in {"pending", "blocked"} or missing_targets:
        missing.append({
            "obligation_id": oid,
            "tier": tier,
            "status": status,
            "reason": "obligation_unimplemented_or_blocked",
            "missing_targets": missing_targets,
            "flow_ids": list(obl.get("flow_ids") or []),
            "task_ids": list(obl.get("task_ids") or []),
            "test_ids": test_ids,
        })
        return False, missing, tier_violations

    if ev_level == "manual" or obl.get("execution_kind") in {"manual", "manual_check"}:
        return True, [], []

    failed_ids = {str(f.get("test_id") or "") for f in failed_tests}

    if test_ids:
        return _check_obligation_test_tiers(_owner,
            test_ids, failed_ids, passed_tests, manifest_tests, oid, tier, ev_level,
            missing, tier_violations, obl,
        )

    if ov_refs or ev_level == "other-verification" or obl.get("execution_kind") == "other_verification":
        matched_ov = [
            entry for tid, entry in passed_tests.items()
            if entry.get("kind") == "other_verification"
            and (
                entry.get("obligation_id") == oid
                or oid in (entry.get("obligation_ids") or [])
                or tid in ov_refs
                or any(ref in str(entry.get("script_path") or "") or ref == tid for ref in ov_refs)
            )
        ]
        if not matched_ov:
            missing.append({
                "obligation_id": oid,
                "tier": tier,
                "other_verification_refs": ov_refs,
                "reason": "other_verification_not_executed_or_missing_evidence",
                "flow_ids": list(obl.get("flow_ids") or []),
                "task_ids": list(obl.get("task_ids") or []),
            })
            return False, missing, tier_violations
        return True, [], []

    # Implementation-object obligation with ready status has no separate test_id unless missing_targets existed.
    if obl.get("execution_kind") in {"implementation_object", "implementation"}:
        return True, [], []

    # Unknown / uncovered obligation: fail closed.
    missing.append({
        "obligation_id": oid,
        "tier": tier,
        "reason": "obligation_lacks_verifiable_evidence",
        "flow_ids": list(obl.get("flow_ids") or []),
        "task_ids": list(obl.get("task_ids") or []),
    })
    return False, missing, tier_violations
