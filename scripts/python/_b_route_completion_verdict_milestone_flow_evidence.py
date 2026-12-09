"""Completion verdict milestone flow evidence."""

from __future__ import annotations


def _record_manifest_flow_subverdicts(
    _owner, manifest_doc, manifest_tests, passed_tests, missing_tests, tier_violations,
    blocking_participants, ch7_failed_flows, scope_doc, loaded_receipts, ch7_manual_by_flow,
    manual_verified_map, existing_required_flow_ids, failed_existing_flows, current_new_flow_ids,
    failed_current_flows, any_protocol_fixture, all_receipts_runtime_verified, payload,
):
    for mf in manifest_doc.get("flows") or []:
        if not isinstance(mf, dict):
            continue
        fid = str(mf.get("id") or "")
        f_ok = True
        required_tids = set(mf.get("test_ids") or [])
        for h in mf.get("handoffs") or []:
            if isinstance(h, dict):
                required_tids.update(h.get("test_ids") or [])
        for tid in sorted(required_tids):
            entry = passed_tests.get(tid)
            if entry is None:
                missing_tests.add(str(tid))
                f_ok = False
                continue
            mtest = manifest_tests.get(tid) or {}
            if str(mtest.get("state") or "").strip().lower() != "implemented":
                f_ok = False
                continue
            req_tier = _owner._normalize_required_tier(str(mtest.get("kind") or ""), mtest.get("evidence_level"))
            tier_ok, tier_reason = _owner._tier_matches_strict(req_tier, entry)
            if not tier_ok:
                tier_violations.append({
                    "obligation_id": f"manifest:{fid}:{tid}",
                    "test_id": tid,
                    "required_tier": req_tier,
                    "actual_tier": _owner._normalize_required_tier(str(entry.get("kind") or ""), entry.get("evidence_level")),
                    "reason": tier_reason,
                })
                f_ok = False
        f_blocking_tasks = [
            t for t in (mf.get("task_ids") or [])
            if type(t) is int and t in blocking_participants
        ]
        f_ch7_ok = fid not in ch7_failed_flows
        f_manual_obs = _owner._collect_manual_obligations_for_scope(scope_doc, loaded_receipts, flow_id=fid)
        f_req_manual = {m["manual_id"] for m in f_manual_obs} | set(ch7_manual_by_flow.get(fid) or [])
        f_pending_manual = sorted(mid for mid in f_req_manual if mid not in manual_verified_map)

        if not f_ok or f_blocking_tasks or not f_ch7_ok:
            if fid in existing_required_flow_ids or fid not in current_new_flow_ids:
                failed_existing_flows.add(fid)
            else:
                failed_current_flows.add(fid)

        f_fully_done = (
            f_ok
            and not f_blocking_tasks
            and f_ch7_ok
            and not f_pending_manual
            and not any_protocol_fixture
            and all_receipts_runtime_verified
        )
        payload["flow_verdicts"][fid] = {
            "flow_id": fid,
            "flow_completed": f_fully_done,
            "flow_status": (
                "completed" if f_fully_done
                else ("manual_pending" if (f_ok and not f_blocking_tasks and f_ch7_ok and f_pending_manual) else "blocked")
            ),
        }
