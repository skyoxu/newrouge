"""Chapter6 recovery candidate recovery scope."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _resolve_candidate_task_scopes(_owner, root_path: Path, tid: int, operation: str | None) -> set[str] | None:
    _ = operation
    has_any_journal_dir = False
    for rel_dir in (
        f"{_owner.op_scope.STORE}/operations",
        "logs/ci/b-route-operations",
        "logs/ci/b-route-chapter4-binding",
        "logs/ci/b-route-stage5-obligations",
    ):
        if _owner.os.path.lexists(root_path / rel_dir):
            has_any_journal_dir = True
            break
    if not has_any_journal_dir:
        return None
    origins_doc = _owner._safe_read_json(root_path / _owner.task_resolver.ORIGINS_PATH)
    if not isinstance(origins_doc, dict) or not isinstance(origins_doc.get("tasks"), list):
        return None
    matched_row: dict[str, Any] | None = None
    for row in origins_doc["tasks"]:
        if isinstance(row, dict) and str(row.get("task_id")) == str(tid):
            matched_row = row
            break
    if matched_row is None:
        return None
    raw_origin = matched_row.get("origin")
    if raw_origin is not None and str(raw_origin) not in {"B", "A", "b_route", "compiled"}:
        return None
    plan_ids: list[str] = []
    for k in ("plan_ids",):
        vals = matched_row.get(k)
        if isinstance(vals, list):
            plan_ids.extend(str(v) for v in vals if str(v).strip())
    for pref in matched_row.get("plan_refs") or []:
        if isinstance(pref, dict) and pref.get("entity_id"):
            plan_ids.append(str(pref["entity_id"]))
    cat_doc = _owner._safe_read_json(root_path / "docs/planning/b-route/catalog.v1.json")
    scopes = set(_owner.op_scope.resource_scopes(plan_ids=plan_ids, task_ids=[tid]))
    if isinstance(cat_doc, dict):
        pset = set(plan_ids)
        for sh in cat_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            sh_plans = {
                str(pr.get("entity_id"))
                for pr in (sh.get("plan_refs") or [])
                if isinstance(pr, dict) and pr.get("entity_id")
            }
            sh_binds = [
                str(br.get("path"))
                for br in (sh.get("binding_refs") or [])
                if isinstance(br, dict) and br.get("path")
            ]
            overlaps_tid = bool(sh_plans & pset)
            if not overlaps_tid:
                for bpath in sh_binds:
                    bdoc = _owner._safe_read_json(root_path / bpath)
                    if not isinstance(bdoc, dict):
                        continue
                    for trow in list(bdoc.get("task_mappings") or []) + list(bdoc.get("task_bindings") or bdoc.get("tasks") or []):
                        if isinstance(trow, dict) and str(trow.get("task_id")) == str(tid):
                            overlaps_tid = True
                            if bdoc.get("plan_id"):
                                scopes.update(_owner.op_scope.resource_scopes(plan_ids=[str(bdoc["plan_id"])]))
                            break
                    if overlaps_tid:
                        break
            if overlaps_tid:
                if sh.get("scope_id"):
                    scopes.add(str(sh["scope_id"]))
                if sh_plans:
                    scopes.update(_owner.op_scope.resource_scopes(plan_ids=sorted(sh_plans)))
    return scopes or None
