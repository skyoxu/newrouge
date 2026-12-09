"""Evidence reuse requirement coverage."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_evidence_reuse_route_authority_reads as _route_authority_reads


def collect_requirement_route_coverage(
    _owner, execution_root: Path, scope_doc: dict[str, Any], flow_ids: list[str], *,
    fallback_requirement_ids: list[str] | None,
) -> dict[str, Any]:
    """Collect unique Requirement verification dispositions and multi-Flow route observable roles."""
    flow_set = {f for f in flow_ids if isinstance(f, str) and f}
    req_ids: set[str] = {r for r in (fallback_requirement_ids or []) if isinstance(r, str) and r}
    dispositions: dict[str, str] = {}
    routes: list[dict[str, Any]] = []
    seen_route: set[tuple[str, str]] = set()
    observable_roles: set[str] = set()

    plan_refs = (scope_doc.get("authority_refs") or {}).get("plan_refs") or []
    for pref in plan_refs:
        pdoc = _route_authority_reads._read_reused_requirement_plan(_owner, execution_root, pref)
        if pdoc is None:
            continue
        for item in pdoc.get("applicability") or []:
            if isinstance(item, dict) and isinstance(item.get("requirement_id"), str) and isinstance(item.get("disposition"), str):
                dispositions.setdefault(item["requirement_id"], item["disposition"])
        for item in pdoc.get("requirement_verification") or []:
            if isinstance(item, dict) and isinstance(item.get("requirement_id"), str) and isinstance(item.get("disposition"), str):
                dispositions[item["requirement_id"]] = item["disposition"]
        for row in pdoc.get("requirement_route_memberships") or []:
            if not isinstance(row, dict):
                continue
            rid = row.get("requirement_id")
            fid = row.get("flow_id")
            if not isinstance(rid, str) or not isinstance(fid, str):
                continue
            if fid in flow_set:
                req_ids.add(rid)
                role = str(row.get("observable_role") or "")
                if role:
                    observable_roles.add(role)
                pair = (rid, fid)
                if pair not in seen_route:
                    seen_route.add(pair)
                    routes.append({
                        "requirement_id": rid,
                        "flow_id": fid,
                        "observable_role": role,
                        "disposition": dispositions.get(rid, "flow"),
                    })
        for fobj in ((pdoc.get("definitions") or {}).get("flows") or []):
            if isinstance(fobj, dict) and fobj.get("id") in flow_set:
                for rid in fobj.get("requirement_ids") or []:
                    if isinstance(rid, str) and rid:
                        req_ids.add(rid)
                        pair = (rid, fobj["id"])
                        if pair not in seen_route:
                            seen_route.add(pair)
                            routes.append({
                                "requirement_id": rid,
                                "flow_id": fobj["id"],
                                "observable_role": "",
                                "disposition": dispositions.get(rid, "flow"),
                            })

    routes.sort(key=lambda r: (r["requirement_id"], r["flow_id"]))
    req_disp = {rid: dispositions.get(rid, "flow") for rid in sorted(req_ids)}
    return {
        "requirement_ids": sorted(req_ids),
        "requirement_dispositions": req_disp,
        "route_memberships": routes,
        "observable_roles": sorted(observable_roles),
    }
