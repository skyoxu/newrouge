"""Task preview preview existing coverage."""

from __future__ import annotations

from typing import Any


def _index_existing_task_coverage(
    _owner, existing_binding, flow_obligation_id, flow_plan_reqs_map, flows_by_id,
    impl_def_req_ids, other_ver_obligation_id, triplet, ver_by_id,
):
    existing_binding_by_tid: dict[int, dict[str, Any]] = {}
    if existing_binding:
        for m in existing_binding.get("task_mappings", []):
            existing_binding_by_tid[m["task_id"]] = m

    # Build a map of what each existing Task historically covers.
    existing_task_coverage: dict[tuple[str, int], dict[str, Any]] = {}
    for view_name, view_map in (("back", triplet["back_by_tid"]), ("gameplay", triplet["gameplay_by_tid"])):
        for tid, vrow in sorted(view_map.items()):
            bm = existing_binding_by_tid.get(tid)
            task_status = triplet["master"][tid].get("status")
            cov_reqs = set(vrow.get("requirement_ids", [])) | set(vrow.get("semantic_refs", []))
            cov_flows: set[str] = set()
            cov_parts: set[str] = set()
            cov_roles: set[str] = set()
            cov_obls: set[str] = set()
            has_binding = bm is not None and any(
                vr["view"] == view_name and vr["business_id"] == vrow["id"] for vr in bm["view_refs"]
            )
            explicit_part_kinds = False
            if has_binding:
                cov_reqs.update(bm.get("requirement_ids", []))
                cov_flows.update(bm.get("flow_ids", []))
                cov_parts.update(bm.get("part_kinds", []))
                cov_roles.update(bm.get("roles", []))
                cov_obls.update(bm.get("obligation_ids", []))
                explicit_part_kinds = True
            else:
                if isinstance(vrow.get("part_kinds"), list):
                    cov_parts.update(pk for pk in vrow["part_kinds"] if pk in _owner.PART_KINDS)
                    explicit_part_kinds = True
                # Without a committed binding, NEVER allow flow_ids alone to satisfy newly introduced
                # Requirements or parts of a Flow; require all plan Requirements (and declared parts).
                for fid, flow in flows_by_id.items():
                    f_reqs = set(flow_plan_reqs_map[fid])
                    f_app_parts = {p["kind"] for p in flow["parts"] if p["applicability"] == "applicable"}
                    reqs_covered = bool(f_reqs) and f_reqs <= cov_reqs
                    parts_covered = (not explicit_part_kinds) or (f_app_parts <= cov_parts)
                    if reqs_covered and parts_covered:
                        cov_flows.add(fid)
                        cov_obls.add(flow_obligation_id[fid])
                        if not explicit_part_kinds:
                            cov_parts.update(f_app_parts)
                    elif fid in vrow.get("flow_ids", []) and task_status != "done" and reqs_covered:
                        cov_flows.add(fid)
                for rid, obl_id in other_ver_obligation_id.items():
                    if rid in cov_reqs:
                        cov_obls.add(obl_id)
                cov_roles.update(
                    _owner._infer_roles(
                        flow_ids=cov_flows,
                        requirement_ids=cov_reqs,
                        part_kinds=cov_parts,
                        ver_by_id=ver_by_id,
                        impl_def_req_ids=impl_def_req_ids,
                    )
                )
            existing_task_coverage[(view_name, tid)] = {
                "task_id": tid,
                "business_id": vrow["id"],
                "view": view_name,
                "status": task_status,
                "has_binding": has_binding,
                "explicit_part_kinds": explicit_part_kinds,
                "requirement_ids": cov_reqs,
                "flow_ids": cov_flows,
                "part_kinds": cov_parts,
                "roles": cov_roles,
                "obligation_ids": cov_obls,
            }
    return existing_task_coverage
