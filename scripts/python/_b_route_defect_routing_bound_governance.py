"""Defect routing bound governance."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_triplet_task_verification_refs(_owner, triplet_info, acceptance_items, bound_test_files):
    for view_key in ("back_task", "gameplay_task"):
        row = triplet_info.get(view_key)
        if not isinstance(row, dict):
            continue
        for acc in row.get("acceptance") or []:
            if isinstance(acc, str) and acc.strip():
                acceptance_items.append(acc.strip())
        for ref in _owner._extract_refs_from_acceptance(list(row.get("acceptance") or [])):
            bound_test_files.add(ref)
        for tref in row.get("test_refs") or []:
            if isinstance(tref, str) and tref.strip():
                bound_test_files.add(_owner._norm_rel(tref))


def _collect_stage5_defect_refs(_owner, gate_res, root_path, applicable_flows, manifest_paths, other_verification_refs):
    stage5 = gate_res.get("stage5_summary")
    if isinstance(stage5, dict):
        for prow in stage5.get("plans") or []:
            if not isinstance(prow, dict):
                continue
            for fid in prow.get("flow_ids") or []:
                if isinstance(fid, str) and fid.strip():
                    applicable_flows.add(fid.strip())
            for mp_item in prow.get("manifest_paths") or []:
                if isinstance(mp_item, str) and mp_item.strip():
                    manifest_paths.append(_owner._norm_rel(mp_item))
            mpath = prow.get("manifest_path")
            if isinstance(mpath, str) and mpath.strip():
                manifest_paths.append(_owner._norm_rel(mpath))
            for opath in prow.get("other_verification_paths") or []:
                if isinstance(opath, str) and opath.strip():
                    other_verification_refs.add(_owner._norm_rel(opath))
            for oref in prow.get("other_verification_refs") or []:
                for op in _owner._extract_owned_ref_paths(oref):
                    other_verification_refs.add(op)
    candidate_brefs = list(gate_res.get("binding_refs") or [])
    if not candidate_brefs:
        cat_doc = _owner.ch6_recovery._safe_read_json(root_path / _owner.records.CATALOG_PATH)
        if isinstance(cat_doc, dict):
            for sh in cat_doc.get("scope_heads") or []:
                if isinstance(sh, dict):
                    for br in sh.get("binding_refs") or []:
                        if isinstance(br, dict) and br.get("path"):
                            candidate_brefs.append(br)
    return candidate_brefs


def _collect_bound_task_obligations(
    _owner, root_path, tid, candidate_brefs, applicable_flows, manifest_paths,
    other_verification_refs, manual_obligations,
):
    for bref in candidate_brefs:
        if not isinstance(bref, dict) or not bref.get("path"):
            continue
        bdoc = _owner.ch6_recovery._safe_read_json(root_path / str(bref["path"]))
        if not isinstance(bdoc, dict):
            continue
        for mref in bdoc.get("manifest_refs") or []:
            for mp in _owner._extract_owned_ref_paths(mref):
                manifest_paths.append(mp)
        for row in bdoc.get("mvg_manifests") or []:
            for mp in _owner._extract_owned_ref_paths(row):
                manifest_paths.append(mp)
        for oref in bdoc.get("other_verification_refs") or []:
            for op in _owner._extract_owned_ref_paths(oref):
                other_verification_refs.add(op)
        for row in bdoc.get("flows") or []:
            if isinstance(row, dict) and row.get("flow_id"):
                applicable_flows.add(str(row["flow_id"]))

        task_obligation_ids: set[str] = set()
        matched_task_mapping = False
        for tmap in bdoc.get("task_mappings") or []:
            if not isinstance(tmap, dict):
                continue
            try:
                if int(tmap.get("task_id")) != tid:
                    continue
            except (TypeError, ValueError):
                continue
            matched_task_mapping = True
            for fid in tmap.get("flow_ids") or []:
                if isinstance(fid, str) and fid.strip():
                    applicable_flows.add(fid.strip())
            for oid in tmap.get("obligation_ids") or []:
                if isinstance(oid, str) and oid.strip():
                    task_obligation_ids.add(oid.strip())

        for ob in bdoc.get("obligations") or []:
            if not isinstance(ob, dict):
                continue
            oid = str(ob.get("id") or "").strip()
            if matched_task_mapping and task_obligation_ids and oid not in task_obligation_ids:
                continue
            if matched_task_mapping and not task_obligation_ids:
                continue
            for fid in ob.get("flow_ids") or []:
                if isinstance(fid, str) and fid.strip():
                    applicable_flows.add(fid.strip())
            for vref in ob.get("verification_refs") or []:
                for vp in _owner._extract_owned_ref_paths(vref):
                    if vp.lower().startswith("docs/testing/mvg/") and vp.lower().endswith(".json"):
                        manifest_paths.append(vp)
                    else:
                        other_verification_refs.add(vp)

        for trow in bdoc.get("task_bindings") or bdoc.get("tasks") or []:
            if not isinstance(trow, dict):
                continue
            if trow.get("task_id") is not None:
                try:
                    if int(trow["task_id"]) != tid:
                        continue
                except (TypeError, ValueError):
                    pass
            for oref in trow.get("other_verification_refs") or []:
                for op in _owner._extract_owned_ref_paths(oref):
                    other_verification_refs.add(op)
            for mzone in trow.get("ui_manual_zones") or []:
                if isinstance(mzone, str) and mzone.strip():
                    manual_obligations.append(mzone.strip())


def _read_bound_defect_manifests(
    _owner, root_path, tid, manifest_paths, manual_obligations, applicable_flows,
    planned_test_files, bound_test_files,
):
    manifest_docs: dict[str, dict[str, Any]] = {}
    seen_manifests: list[str] = []
    for mp in manifest_paths:
        if mp in seen_manifests:
            continue
        seen_manifests.append(mp)
        mdoc = _owner.ch6_recovery._safe_read_json(root_path / mp)
        if not isinstance(mdoc, dict):
            continue
        manifest_docs[mp] = mdoc
        cov = mdoc.get("coverage") if isinstance(mdoc.get("coverage"), dict) else {}
        for claim in cov.get("excluded_claims") or []:
            if isinstance(claim, str) and claim.strip():
                manual_obligations.append(claim.strip())
        task_flows_in_manifest: set[str] = set()
        task_test_ids: set[str] = set()
        for frow in mdoc.get("flows") or []:
            if not isinstance(frow, dict):
                continue
            ftids = set()
            for ft in frow.get("task_ids") or []:
                try:
                    ftids.add(int(ft))
                except (TypeError, ValueError):
                    pass
            if tid in ftids:
                fid = str(frow.get("id") or "").strip()
                if fid:
                    applicable_flows.add(fid)
                    task_flows_in_manifest.add(fid)
                for test_id in frow.get("test_ids") or []:
                    if isinstance(test_id, str) and test_id.strip():
                        task_test_ids.add(test_id.strip())
        for trow in mdoc.get("tests") or []:
            if not isinstance(trow, dict):
                continue
            test_id = str(trow.get("id") or "").strip()
            tpath = _owner._norm_rel(str(trow.get("path") or ""))
            state = str(trow.get("state") or "implemented").strip().lower()
            if not task_test_ids or test_id not in task_test_ids:
                continue
            if not tpath:
                continue
            if state == "planned":
                planned_test_files.add(tpath)
                bound_test_files.discard(tpath)
            else:
                bound_test_files.add(tpath)
    return manifest_docs, seen_manifests


def _recover_planned_readiness_verification_refs(_owner, root_path, tid, planned_test_files, bound_test_files):
    for ch5_rel in (
        f"logs/ci/chapter5/reconciliation/task-{tid}.json",
        f"logs/ci/chapter5/readiness/task-{tid}.json",
    ):
        ch5_doc = _owner.ch6_recovery._safe_read_json(root_path / ch5_rel)
        if not isinstance(ch5_doc, dict):
            continue
        ps = ch5_doc.get("planned_summary")
        if isinstance(ps, dict):
            for pt in ps.get("planned_tests") or []:
                if isinstance(pt, dict) and str(pt.get("state") or "").strip().lower() == "planned":
                    pt_path = _owner._norm_rel(str(pt.get("path") or ""))
                    if pt_path:
                        planned_test_files.add(pt_path)
                        bound_test_files.discard(pt_path)


def _collect_bound_obligations(
    _owner, root_path: Path, tid: int, triplet_info: dict[str, Any],
    gate_res: dict[str, Any] | None,
) -> dict[str, Any]:
    """Extract committed plan_refs, binding_refs, flows, tests, contracts, manifests, and manual obligations."""
    bound_test_files: set[str] = set()
    planned_test_files: set[str] = set()
    other_verification_refs: set[str] = set()
    applicable_flows: set[str] = set()
    manifest_paths: list[str] = []
    manual_obligations: list[str] = []
    acceptance_items: list[str] = []

    _read_triplet_task_verification_refs(_owner, triplet_info, acceptance_items, bound_test_files)

    if isinstance(gate_res, dict):
        candidate_brefs = _collect_stage5_defect_refs(_owner,
            gate_res, root_path, applicable_flows, manifest_paths, other_verification_refs,
        )
        _collect_bound_task_obligations(_owner,
            root_path, tid, candidate_brefs, applicable_flows, manifest_paths, other_verification_refs, manual_obligations,
        )

    # Inspect ONLY bound MVG manifests (NEVER glob unrelated manifests for non-Flow tasks!).
    manifest_docs, seen_manifests = _read_bound_defect_manifests(_owner,
        root_path, tid, manifest_paths, manual_obligations, applicable_flows, planned_test_files, bound_test_files,
    )

    # Also consult Chapter 5 reconciliation/readiness planned_summary when a bound MVG manifest was deleted on disk.
    _recover_planned_readiness_verification_refs(_owner, root_path, tid, planned_test_files, bound_test_files)

    # Remove planned tests from implemented set if explicitly listed as planned.
    implemented_tests = sorted(bound_test_files - planned_test_files - other_verification_refs)
    return {
        "acceptance_items": acceptance_items,
        "implemented_test_files": implemented_tests,
        "planned_test_files": sorted(planned_test_files),
        "other_verification_refs": sorted(other_verification_refs),
        "applicable_flow_ids": sorted(applicable_flows),
        "manifest_paths": seen_manifests,
        "manifest_docs": manifest_docs,
        "manual_obligations": sorted(set(manual_obligations)),
    }
