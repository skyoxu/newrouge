"""Completion verdict task flow obligations."""

from __future__ import annotations

from typing import Any


def _check_parent_flow_scope_obligations(
    _owner, fid, manifest_doc, bindings, master_tasks, scope_doc, manual_verified_map,
    passed_tests, failed_tests, manifest_tests,
):
    f_missing_tasks: set[int] = set()
    f_missing_tests: set[str] = set()
    f_missing_impls: set[str] = set()
    f_missing_ch7: set[str] = set()
    f_pending_manual: list[str] = []

    flow_dedicated = _owner._compute_dedicated_integration_owners(manifest_doc, bindings, flow_id=fid)
    flow_tids: set[int] = set()
    if isinstance(manifest_doc, dict):
        for f in manifest_doc.get("flows") or []:
            if isinstance(f, dict) and f.get("id") == fid:
                flow_tids.update(t for t in (f.get("task_ids") or []) if type(t) is int)
    for binfo in bindings.values():
        for tm in (binfo.get("doc") or {}).get("task_mappings") or []:
            if isinstance(tm, dict) and fid in (tm.get("flow_ids") or []) and type(tm.get("task_id")) is int:
                flow_tids.add(tm["task_id"])
    for ftid in sorted(flow_tids):
        if ftid in flow_dedicated:
            continue
        status = str((master_tasks.get(ftid) or {}).get("status") or "").strip().lower()
        if status != "done":
            f_missing_tasks.add(ftid)

    for obl in scope_doc.get("obligations") or []:
        if not isinstance(obl, dict) or fid not in (obl.get("flow_ids") or []):
            continue
        if obl.get("tier") not in _owner.vs.CURRENT_TIERS:
            continue
        if obl.get("evidence_level") == "manual" or obl.get("execution_kind") in {"manual", "manual_check"}:
            mid = str(obl.get("obligation_id") or "")
            if mid and mid not in manual_verified_map:
                f_pending_manual.append(mid)
            continue
        sat, miss, tv = _owner._evaluate_obligation_satisfaction(obl, passed_tests, failed_tests, manifest_tests)
        if not sat:
            for m in miss:
                if m.get("reason") == "obligation_unimplemented_or_blocked":
                    f_missing_impls.add(str(obl.get("obligation_id") or ""))
                    for mt in m.get("missing_targets") or []:
                        f_missing_impls.add(str(mt))
                for mtid in m.get("test_ids") or []:
                    f_missing_tests.add(str(mtid))
                if m.get("test_id"):
                    f_missing_tests.add(str(m["test_id"]))
        if tv:
            for v in tv:
                f_missing_tests.add(str(v.get("test_id") or obl.get("obligation_id")))
    return f_missing_tasks, f_missing_tests, f_missing_impls, f_missing_ch7, f_pending_manual


def _observe_parent_flow_readiness(
    _owner, fid, manifest_doc, passed_tests, f_missing_tests, root, scope_doc,
    chapter7_slice_report, plans, bindings, f_missing_ch7, manual_verified_map, f_pending_manual,
    loaded_receipts, f_missing_tasks, f_missing_impls,
):
    if isinstance(manifest_doc, dict):
        for f in manifest_doc.get("flows") or []:
            if isinstance(f, dict) and f.get("id") == fid:
                for test_id in f.get("test_ids") or []:
                    if test_id not in passed_tests:
                        f_missing_tests.add(str(test_id))

    _, _, f_ch7_missing, f_ch7_manual = _owner._verify_chapter7_for_flow(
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
    f_missing_ch7.update(f_ch7_missing)
    for mid in f_ch7_manual:
        if mid not in manual_verified_map and mid not in f_pending_manual:
            f_pending_manual.append(mid)

    for mo in _owner._collect_manual_obligations_for_scope(scope_doc, loaded_receipts, flow_id=fid):
        if mo["manual_id"] not in manual_verified_map and mo["manual_id"] not in f_pending_manual:
            f_pending_manual.append(mo["manual_id"])

    f_status = "pending" if (f_missing_tasks or f_missing_impls or f_pending_manual or f_missing_ch7) else (
        "blocked" if f_missing_tests else "ready_for_flow_verdict"
    )
    return f_status


def _summarize_incomplete_parent_flows(
    _owner, mapped_flows, manifest_doc, bindings, master_tasks, scope_doc, manual_verified_map,
    passed_tests, failed_tests, manifest_tests, root, chapter7_slice_report, plans,
    loaded_receipts, local_pending_manual,
):
    missing_tasks: set[int] = set()
    missing_tests: set[str] = set()
    missing_impls: set[str] = set()
    missing_ch7: set[str] = set()
    pending_manual: list[str] = list(local_pending_manual)
    flow_verdicts: dict[str, dict[str, Any]] = {}

    for fid in sorted(mapped_flows):
        (f_missing_tasks, f_missing_tests, f_missing_impls, f_missing_ch7,
         f_pending_manual) = _check_parent_flow_scope_obligations(_owner,
            fid, manifest_doc, bindings, master_tasks, scope_doc, manual_verified_map,
            passed_tests, failed_tests, manifest_tests,
        )
        f_status = _observe_parent_flow_readiness(_owner,
            fid, manifest_doc, passed_tests, f_missing_tests, root, scope_doc, chapter7_slice_report,
            plans, bindings, f_missing_ch7, manual_verified_map, f_pending_manual, loaded_receipts,
            f_missing_tasks, f_missing_impls,
        )
        flow_verdicts[fid] = {
            "flow_id": fid,
            "flow_completed": False,
            "flow_status": "pending" if f_status == "ready_for_flow_verdict" else f_status,
            "missing_tasks": sorted(f_missing_tasks),
            "missing_tests": sorted(f_missing_tests),
            "missing_implementations": sorted(f_missing_impls),
            "missing_chapter7_slices": sorted(f_missing_ch7),
            "pending_manual_obligations": sorted(set(f_pending_manual)),
        }
        missing_tasks |= f_missing_tasks
        missing_tests |= f_missing_tests
        missing_impls |= f_missing_impls
        missing_ch7 |= f_missing_ch7
        pending_manual.extend(f_pending_manual)
    return missing_tasks, missing_tests, missing_impls, missing_ch7, pending_manual, flow_verdicts
