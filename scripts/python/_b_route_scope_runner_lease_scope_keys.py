"""Scope runner lease scope keys."""

from __future__ import annotations

from typing import Any


def _compute_business_scope_keys(
    _owner, scope_doc: dict[str, Any], manifest_rel: str, *, manifest_doc: dict[str, Any] | None,
    is_superset: bool,
) -> tuple[str, ...]:
    """Compute exact business scope lease keys (including obligation tasks & superset resources) without WRITER_SCOPE."""
    boundary = scope_doc.get("delivery_boundary") or {}
    plan_ids = set(boundary.get("in_scope_plan_ids") or [])
    flow_ids = set(boundary.get("in_scope_flow_ids") or [])
    task_ids = set(boundary.get("in_scope_task_ids") or [])
    req_ids = set(boundary.get("in_scope_requirement_ids") or [])
    target_paths = {manifest_rel}
    for obl in scope_doc.get("obligations") or []:
        if not isinstance(obl, dict) or obl.get("tier") not in {"existing_required", "current_new"}:
            continue
        owner = (obl.get("semantic_owner") or {}).get("owner_plan_id")
        if isinstance(owner, str) and owner:
            plan_ids.add(owner)
        for fid in obl.get("flow_ids") or []:
            if isinstance(fid, str) and fid:
                flow_ids.add(fid)
        for rid in obl.get("requirement_ids") or []:
            if isinstance(rid, str) and rid:
                req_ids.add(rid)
        for tid in obl.get("task_ids") or []:
            if type(tid) is int and tid >= 1:
                task_ids.add(tid)
    for item in (scope_doc.get("execution_plan") or {}).get("executable_tests") or []:
        if isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"]:
            target_paths.add(item["path"])

    effective_superset = bool(
        is_superset or (scope_doc.get("impact_binding") or {}).get("conservative_expanded")
    )
    if effective_superset and isinstance(manifest_doc, dict):
        for flow in manifest_doc.get("flows") or []:
            if not isinstance(flow, dict):
                continue
            fid = flow.get("id")
            if isinstance(fid, str) and fid:
                flow_ids.add(fid)
            for tid in flow.get("task_ids") or []:
                if type(tid) is int and tid >= 1:
                    task_ids.add(tid)
            for rid in flow.get("requirement_ids") or []:
                if isinstance(rid, str) and rid:
                    req_ids.add(rid)
            for sp in flow.get("source_paths") or []:
                if isinstance(sp, str) and sp:
                    target_paths.add(sp)
            for edge in flow.get("handoffs") or []:
                if isinstance(edge, dict) and isinstance(edge.get("contract_ref"), str) and edge["contract_ref"]:
                    target_paths.add(edge["contract_ref"])
        for t in manifest_doc.get("tests") or []:
            if isinstance(t, dict) and t.get("state") == "implemented" and isinstance(t.get("path"), str) and t["path"]:
                target_paths.add(t["path"])

    def _valid_biz(values: set[str]) -> list[str]:
        out = []
        for v in sorted(values):
            try:
                out.append(_owner.codec.validate_business_id(v))
            except _owner.codec.CodecError:
                continue
        return out

    valid_tasks = []
    for t in sorted(task_ids):
        if type(t) is int and t >= 1:
            valid_tasks.append(t)

    return _owner.op_scope.resource_scopes(
        target_paths=sorted(target_paths),
        plan_ids=_valid_biz(plan_ids),
        requirement_ids=_valid_biz(req_ids),
        flow_ids=_valid_biz(flow_ids),
        task_ids=valid_tasks,
    )
