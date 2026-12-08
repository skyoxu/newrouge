"""Completion verdict chapter7 verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _flow_requires_chapter7(
    _owner, flow_id: str, plans: dict[str, dict[str, Any]], bindings: dict[str, dict[str, Any]],
    manifest_doc: dict[str, Any] | None, scope: dict[str, Any] | None,
) -> bool:
    flow_plan_ids: set[str] = set()
    for pid, pinfo in plans.items():
        flows = ((pinfo.get("doc") or {}).get("definitions") or {}).get("flows") or []
        for f in flows:
            if isinstance(f, dict) and f.get("id") == flow_id:
                flow_plan_ids.add(pid)
                ui = f.get("ui")
                if isinstance(ui, dict):
                    if str(ui.get("applicability") or "").strip().lower() == "applicable":
                        return True
                    for sref in ui.get("scene_refs") or []:
                        if isinstance(sref, str) and sref.strip().lower().endswith(".tscn"):
                            return True
    for pid, binfo in bindings.items():
        bdoc = binfo.get("doc") or {}
        flow_tids = {
            tm["task_id"]
            for tm in (bdoc.get("task_mappings") or [])
            if isinstance(tm, dict) and flow_id in (tm.get("flow_ids") or []) and type(tm.get("task_id")) is int
        }
        in_plan = pid in flow_plan_ids or bool(flow_tids)
        if not in_plan:
            continue
        for part in bdoc.get("parts") or []:
            if not isinstance(part, dict):
                continue
            p_kind = str(part.get("kind") or "").strip().lower()
            p_path = str(part.get("path") or part.get("ref") or "").strip().lower()
            if p_kind in {"scene", "ui"} or p_path.endswith(".tscn"):
                return True
        for obj in bdoc.get("implementation_objects") or []:
            if not isinstance(obj, dict):
                continue
            obj_flows = set(str(f) for f in (obj.get("flow_ids") or []) if isinstance(f, str))
            obj_tids = {t for t in (obj.get("responsible_task_ids") or []) if type(t) is int}
            if obj_flows and flow_id not in obj_flows and not (obj_tids & flow_tids):
                continue
            if str(obj.get("kind") or "").strip().lower() in {"scene", "ui"}:
                return True
            tref = obj.get("target_ref")
            if isinstance(tref, dict):
                for f in tref.get("files") or []:
                    if isinstance(f, dict) and str(f.get("path") or "").strip().lower().endswith(".tscn"):
                        return True
    if isinstance(manifest_doc, dict):
        for mf in manifest_doc.get("flows") or []:
            if isinstance(mf, dict) and mf.get("id") == flow_id:
                for sp in mf.get("source_paths") or []:
                    if isinstance(sp, str) and sp.strip().lower().endswith(".tscn"):
                        return True
    if isinstance(scope, dict):
        for obl in scope.get("obligations") or []:
            if not isinstance(obl, dict) or flow_id not in (obl.get("flow_ids") or []):
                continue
            if obl.get("tier") in _owner.vs.CURRENT_TIERS and obl.get("evidence_level") in {"engine-input", "scene-method", "static-wiring"}:
                if obl.get("evidence_level") == "static-wiring" or any(
                    str(t).lower().endswith(".tscn") for t in (obl.get("missing_targets") or [])
                ):
                    return True
    return False


def _verify_chapter7_for_flow(
    _owner, root: Path, *, flow_id: str, scope_doc: dict[str, Any] | None,
    chapter7_slice_report: str | None, plans: dict[str, dict[str, Any]],
    bindings: dict[str, dict[str, Any]], manifest_doc: dict[str, Any] | None,
    strict_report_flow_match: bool, passed_tests: dict[str, dict[str, Any]] | None,
) -> tuple[bool, dict[str, Any] | None, list[str], list[str]]:
    """Verify Chapter 7 UI closure for a Flow (report with live InputSet check, or live slice evaluation)."""
    requires_ch7 = _owner._flow_requires_chapter7(flow_id, plans, bindings, manifest_doc, scope_doc)
    accepted_flow_ids = {flow_id}
    cat_file = root / "docs" / "planning" / "b-route" / "catalog.v1.json"
    if cat_file.is_file():
        try:
            cat_doc = _owner.codec.strict_json_loads(cat_file.read_bytes())
            for sh in (cat_doc.get("scope_heads") or []) if isinstance(cat_doc, dict) else []:
                if isinstance(sh, dict) and sh.get("scope_id") == flow_id:
                    for pref in list(sh.get("plan_refs") or []) + list(sh.get("binding_refs") or []):
                        pid = pref.get("entity_id") if isinstance(pref, dict) else None
                        pflows = (((plans.get(pid) or {}).get("doc") or {}).get("definitions") or {}).get("flows") or []
                        if len(pflows) == 1 and isinstance(pflows[0], dict) and isinstance(pflows[0].get("id"), str):
                            accepted_flow_ids.add(pflows[0]["id"])
        except (OSError, _owner.codec.CodecError):
            pass
    if chapter7_slice_report is not None:
        c7_doc, c7_rel = _owner._load_and_verify_chapter7_report(
            root,
            chapter7_slice_report,
            expected_flow_id=flow_id if strict_report_flow_match else None,
            allowed_flow_ids=accepted_flow_ids if strict_report_flow_match else None,
            expected_input_set_digest=scope_doc.get("input_set_digest") if scope_doc else None,
        )
        rep_flow = c7_doc.get("target_flow_id")
        if rep_flow is None or rep_flow in accepted_flow_ids:
            c7_ok = _owner._is_ch7_doc_satisfied(c7_doc, passed_tests=passed_tests)
            manual_items = _owner._extract_ch7_manual_ids(c7_doc)
            summary = {
                "report_path": c7_rel,
                "flow_id": flow_id,
                "ok": c7_ok,
                "ui_applicability": c7_doc.get("ui_applicability"),
                "wiring_static_ok": bool(
                    isinstance(c7_doc.get("wiring_inspection"), dict)
                    and c7_doc["wiring_inspection"].get("wiring_static_ok") is True
                ),
            }
            missing = [] if c7_ok else [f"chapter7:{flow_id}:incomplete_or_blocked"]
            return c7_ok, summary, missing, manual_items
    if not requires_ch7:
        return True, None, [], []
    # Live Chapter 7 slice evaluation when no matching report was provided for a UI-applicable Flow
    live_c7 = _owner.ch7_slice.evaluate_chapter7_slice(root, flow_id=flow_id)
    live_ok = _owner._is_ch7_doc_satisfied(live_c7, passed_tests=passed_tests)
    manual_items = _owner._extract_ch7_manual_ids(live_c7)
    wi = live_c7.get("wiring_inspection")
    summary = {
        "live_evaluated": True,
        "flow_id": flow_id,
        "ok": live_ok,
        "ui_applicability": live_c7.get("ui_applicability"),
        "wiring_static_ok": bool(isinstance(wi, dict) and wi.get("wiring_static_ok") is True),
    }
    missing = [] if live_ok else [f"chapter7:{flow_id}:missing_verified_ui_closure"]
    return live_ok, summary, missing, manual_items


def _is_flow_out_of_scope_future(_owner, fc: dict[str, Any]) -> bool:
    if fc.get("classification") == "out_of_scope_future":
        return True
    return (
        fc.get("has_out_of_scope_future") is True
        and not fc.get("in_current_delivery_scope")
        and not fc.get("has_existing_required")
        and not fc.get("has_current_new")
    )
