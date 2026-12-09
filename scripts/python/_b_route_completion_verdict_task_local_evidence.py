"""Completion verdict task local evidence."""

from __future__ import annotations

from typing import Any


def _verify_task_local_scope_obligations(
    _owner, scope_doc, tid, tid_assigned_oids, manual_verified_map, test_ref_owners,
    tid_handoff_test_ids, manifest_tests, passed_tests, failed_tests,
):
    local_missing: list[dict[str, Any]] = []
    local_tier_violations: list[dict[str, Any]] = []
    local_pending_manual: list[str] = []
    evaluated_local_count = 0
    checked_test_ids: set[str] = set()
    task_requires_runtime = False

    # Map ALL of tid's own obligations from VerificationScope (never skip multi-task shared obligations!)
    for obl in scope_doc.get("obligations") or []:
        if not isinstance(obl, dict):
            continue
        if obl.get("tier") not in _owner.vs.CURRENT_TIERS:
            continue
        oid = str(obl.get("obligation_id") or "")
        obl_tids = {t for t in (obl.get("task_ids") or []) if type(t) is int}
        obl_test_ids = [str(t) for t in (obl.get("test_ids") or []) if isinstance(t, str) and t.strip()]
        is_manual = obl.get("evidence_level") == "manual" or obl.get("execution_kind") in {"manual", "manual_check"}

        is_sole_task = obl_tids == {tid}
        is_assigned = oid in tid_assigned_oids
        if is_manual:
            if is_sole_task or is_assigned:
                evaluated_local_count += 1
                if oid and oid not in manual_verified_map:
                    local_pending_manual.append(oid)
            continue

        include_obl = False
        if is_sole_task or is_assigned:
            include_obl = True
        elif tid in obl_tids:
            if obl_test_ids:
                # Include if ANY test belongs to tid's test_refs, OR is a shared test not exclusively in another sibling's test_refs
                for mt_id in obl_test_ids:
                    owners_set = test_ref_owners.get(mt_id, set())
                    if tid in owners_set or not owners_set or mt_id in tid_handoff_test_ids:
                        include_obl = True
                        break
            else:
                # Pending/unimplemented current_new or binding obligation mentioning tid
                include_obl = True

        if not include_obl:
            continue

        evaluated_local_count += 1
        checked_test_ids.update(obl_test_ids)
        if any((manifest_tests.get(mt_id) or {}).get("kind") in {"dotnet", "gdunit"} for mt_id in obl_test_ids):
            task_requires_runtime = True
        elif obl.get("evidence_level") in {"engine-input", "scene-method", "domain-xunit", "domain-integration", "godot-gdunit"}:
            task_requires_runtime = True

        sat, miss, tv = _owner._evaluate_obligation_satisfaction(obl, passed_tests, failed_tests, manifest_tests)
        if not sat:
            local_missing.extend(miss)
        local_tier_violations.extend(tv)
    return (local_missing, local_tier_violations, local_pending_manual, evaluated_local_count,
            checked_test_ids, task_requires_runtime)


def _verify_task_direct_runtime_tests(
    _owner, tid, tid_test_ref_ids, tid_handoff_test_ids, checked_test_ids, manifest_tests,
    passed_tests, local_missing, local_tier_violations, evaluated_local_count,
    task_requires_runtime,
):
    direct_local_tests = (tid_test_ref_ids | tid_handoff_test_ids) - checked_test_ids
    for mt_id in sorted(direct_local_tests):
        evaluated_local_count += 1
        mtest = manifest_tests.get(mt_id) or {}
        if mtest.get("kind") in {"dotnet", "gdunit"}:
            task_requires_runtime = True
        entry = passed_tests.get(mt_id)
        if entry is None:
            local_missing.append({
                "obligation_id": f"task:{tid}:test:{mt_id}",
                "test_id": mt_id,
                "reason": "task_local_test_not_executed_or_failed",
                "task_ids": [tid],
            })
            continue
        req_tier = _owner._normalize_required_tier(str(mtest.get("kind") or ""), mtest.get("evidence_level"))
        tier_ok, tier_reason = _owner._tier_matches_strict(req_tier, entry)
        if not tier_ok:
            local_tier_violations.append({
                "obligation_id": f"task:{tid}:test:{mt_id}",
                "test_id": mt_id,
                "required_tier": req_tier,
                "actual_tier": _owner._normalize_required_tier(str(entry.get("kind") or ""), entry.get("evidence_level")),
                "reason": tier_reason,
            })
    return evaluated_local_count, task_requires_runtime


def _finish_task_local_evidence(
    _owner, handoff_doc, evaluated_local_count, passed_tests, tid, local_missing,
    manual_verified_map, local_pending_manual, skipped_tests, local_tier_violations,
    any_protocol_fixture, task_requires_runtime, all_receipts_runtime_verified, payload,
):
    if isinstance(handoff_doc, dict):
        for ht_key in ("required_regressions", "planned_tests"):
            for req_t in handoff_doc.get(ht_key) or []:
                rt = str(req_t)
                if not rt.strip():
                    continue
                evaluated_local_count += 1
                if rt not in passed_tests:
                    local_missing.append({
                        "obligation_id": f"handoff:{tid}:{ht_key}:{rt}",
                        "test_id": rt,
                        "reason": f"handoff_{ht_key}_not_verified",
                        "task_ids": [tid],
                    })
        for hm in handoff_doc.get("manual_obligations") or []:
            hmid = str(hm).strip()
            if hmid:
                evaluated_local_count += 1
                if hmid not in manual_verified_map and hmid not in local_pending_manual:
                    local_pending_manual.append(hmid)

    # NEVER fall back to arbitrary unrelated passed_tests! Require at least one mapped local obligation.
    if evaluated_local_count == 0:
        local_missing.append({
            "obligation_id": f"task:{tid}:local",
            "reason": "no_mapped_task_local_obligations_in_scope",
            "task_ids": [tid],
        })

    if skipped_tests:
        local_missing.append({"reason": "skipped_tests_present", "skipped_tests": skipped_tests})

    local_automated_ok = not local_missing and not local_tier_violations and not skipped_tests
    if any_protocol_fixture or (task_requires_runtime and not all_receipts_runtime_verified):
        payload["protocol_fixture_satisfied_only"] = local_automated_ok
        task_local_ok = False
    else:
        task_local_ok = local_automated_ok and not local_pending_manual

    payload["task_local_satisfied"] = task_local_ok
    payload["manual_pending"] = bool(local_pending_manual)
    payload["evidence_tier_violations"] = local_tier_violations
    return local_automated_ok, task_local_ok
