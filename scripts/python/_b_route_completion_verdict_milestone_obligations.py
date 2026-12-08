"""Completion verdict milestone obligations."""

from __future__ import annotations

from typing import Any


def _identify_milestone_blocking_participants(_owner, manifest_doc, coverage, dedicated_owners, master_tasks, payload):
    manifest_task_ids = sorted({
        tid
        for f in (manifest_doc.get("flows") or [])
        if isinstance(f, dict)
        for tid in (f.get("task_ids") or [])
        if type(tid) is int
    })
    declared_blockers = {
        tid for tid in (coverage.get("blocking_task_ids") or [])
        if type(tid) is int and tid not in dedicated_owners
    }
    blocking_participants = sorted(
        {
            tid for tid in manifest_task_ids
            if tid not in dedicated_owners
            and str((master_tasks.get(tid) or {}).get("status") or "").strip().lower() != "done"
        }
        | declared_blockers
    )
    payload["blocking_participant_task_ids"] = blocking_participants
    return blocking_participants


def _observe_milestone_automated_checks(_owner, manifest_doc, scope_doc, passed_tests, failed_tests, manifest_tests):
    missing_tests: set[str] = set()
    missing_impls: set[str] = set()
    tier_violations: list[dict[str, Any]] = []
    failed_existing_flows: set[str] = set()
    failed_current_flows: set[str] = set()

    # Enforce every test in cumulative full manifest has state == "implemented"
    for mtest in manifest_doc.get("tests") or []:
        if not isinstance(mtest, dict):
            continue
        mt_id = str(mtest.get("id") or "")
        if str(mtest.get("state") or "").strip().lower() != "implemented":
            missing_impls.add(f"planned_manifest_test:{mt_id}")
            missing_tests.add(mt_id)

    for obl in scope_doc.get("obligations") or []:
        if not isinstance(obl, dict):
            continue
        tier = str(obl.get("tier") or "")
        if tier not in _owner.vs.CURRENT_TIERS:
            continue
        if obl.get("evidence_level") == "manual" or obl.get("execution_kind") in {"manual", "manual_check"}:
            continue
        sat, miss, tv = _owner._evaluate_obligation_satisfaction(obl, passed_tests, failed_tests, manifest_tests)
        if not sat or tv:
            for fid in obl.get("flow_ids") or []:
                if tier == "existing_required":
                    failed_existing_flows.add(str(fid))
                else:
                    failed_current_flows.add(str(fid))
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
    return missing_tests, missing_impls, tier_violations, failed_existing_flows, failed_current_flows


def _track_omitted_milestone_flows(
    _owner, manifest_doc, plans, in_scope_flow_ids, out_of_scope_flow_ids, missing_impls,
    existing_required_flow_ids, failed_existing_flows, failed_current_flows,
):
    manifest_flow_ids = {
        str(mf.get("id")) for mf in (manifest_doc.get("flows") or [])
        if isinstance(mf, dict) and mf.get("id")
    }
    committed_plan_flow_ids = {
        str(pf.get("id"))
        for pinfo in plans.values()
        for pf in (((pinfo.get("doc") or {}).get("definitions") or {}).get("flows") or [])
        if isinstance(pf, dict) and pf.get("id")
    }
    omitted_in_scope_flows = sorted(
        (in_scope_flow_ids | (committed_plan_flow_ids - out_of_scope_flow_ids)) - manifest_flow_ids
    )
    for ofid in omitted_in_scope_flows:
        missing_impls.add(f"manifest_omitted_flow:{ofid}")
        if ofid in existing_required_flow_ids:
            failed_existing_flows.add(ofid)
        else:
            failed_current_flows.add(ofid)
    return manifest_flow_ids
