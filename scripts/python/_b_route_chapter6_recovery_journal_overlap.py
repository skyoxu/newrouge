"""Chapter6 recovery journal overlap."""

from __future__ import annotations

from typing import Any


def _extract_doc_task_ids(_owner, doc: dict[str, Any]) -> set[int]:
    out: set[int] = set()
    for key in ("task_id",):
        val = doc.get(key)
        if type(val) is int and not isinstance(val, bool) and val >= 1:
            out.add(val)
        elif type(val) is str and val.isdigit() and val.isascii() and int(val) >= 1:
            out.add(int(val))
    for key in ("task_ids",):
        vals = doc.get(key)
        if isinstance(vals, list):
            for v in vals:
                if type(v) is int and not isinstance(v, bool) and v >= 1:
                    out.add(v)
                elif type(v) is str and v.isdigit() and v.isascii() and int(v) >= 1:
                    out.add(int(v))
    frozen = doc.get("frozen")
    if isinstance(frozen, dict):
        alloc = frozen.get("allocations")
        if isinstance(alloc, dict):
            for trow in alloc.get("task_definitions") or []:
                if isinstance(trow, dict):
                    out.update(_owner._extract_doc_task_ids(trow))
        req = frozen.get("request")
        if isinstance(req, dict):
            out.update(_owner._extract_doc_task_ids(req))
    req_top = doc.get("request")
    if isinstance(req_top, dict):
        out.update(_owner._extract_doc_task_ids(req_top))
    return out


def _operation_overlaps_scope(_owner, doc: dict[str, Any], tid: int, scope_set: set[str] | None) -> bool:
    if scope_set is None:
        return True
    doc_tids = _owner._extract_doc_task_ids(doc)
    if tid >= 1 and tid in doc_tids:
        return True
    raw_scopes: list[Any] = []
    for src in (doc, doc.get("frozen") if isinstance(doc.get("frozen"), dict) else None):
        if isinstance(src, dict):
            for k in ("scope_ids", "scopes"):
                vals = src.get(k)
                if isinstance(vals, list):
                    raw_scopes.extend(vals)
            pid = src.get("plan_id")
            if isinstance(pid, str) and pid.strip():
                raw_scopes.extend(_owner.op_scope.resource_scopes(plan_ids=[pid.strip()]))
    op_scopes = {str(s).strip() for s in raw_scopes if isinstance(s, str) and str(s).strip()}
    for dtid in doc_tids:
        op_scopes.update(_owner.op_scope.resource_scopes(task_ids=[dtid]))
    if not op_scopes:
        return True
    return bool(op_scopes & scope_set)
