"""Scope runner wiring targets."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_scope_wiring_participants(_owner, scope_doc, selected_flow_ids, manifest_doc, is_superset, scenes, adapters):
    boundary = scope_doc.get("delivery_boundary") or {}
    in_scope_flows: set[str] = set(selected_flow_ids) | set(boundary.get("in_scope_flow_ids") or [])
    in_scope_tasks: set[int] = {t for t in (boundary.get("in_scope_task_ids") or []) if type(t) is int and t >= 1}
    in_scope_plans: set[str] = set(boundary.get("in_scope_plan_ids") or [])
    for obl in scope_doc.get("obligations") or []:
        if not isinstance(obl, dict) or obl.get("tier") not in {"existing_required", "current_new"}:
            continue
        in_scope_flows.update(f for f in (obl.get("flow_ids") or []) if isinstance(f, str) and f)
        in_scope_tasks.update(t for t in (obl.get("task_ids") or []) if type(t) is int and t >= 1)
        owner_pid = (obl.get("semantic_owner") or {}).get("owner_plan_id")
        if isinstance(owner_pid, str) and owner_pid:
            in_scope_plans.add(owner_pid)

    for flow in manifest_doc.get("flows") or []:
        if not isinstance(flow, dict):
            continue
        fid = flow.get("id")
        if not is_superset and fid not in selected_flow_ids:
            continue
        if is_superset:
            if isinstance(fid, str) and fid:
                in_scope_flows.add(fid)
            in_scope_tasks.update(t for t in (flow.get("task_ids") or []) if type(t) is int and t >= 1)
        for sp in flow.get("source_paths") or []:
            if isinstance(sp, str):
                if sp.endswith(".tscn"):
                    scenes.add(sp)
                elif sp.startswith("Game.Godot/") and sp.endswith((".cs", ".gd")):
                    adapters.add(sp)

    for obl in scope_doc.get("obligations") or []:
        if not isinstance(obl, dict):
            continue
        if obl.get("tier") not in {"existing_required", "current_new"}:
            continue
        for ref in obl.get("source_refs") or []:
            if isinstance(ref, str):
                if ref.endswith(".tscn"):
                    scenes.add(ref)
                elif ref.startswith("Game.Godot/") and ref.endswith((".cs", ".gd")):
                    adapters.add(ref)
        for ref in obl.get("implementation_refs") or []:
            if isinstance(ref, str):
                if ref.endswith(".tscn"):
                    scenes.add(ref)
                elif ref.startswith("Game.Godot/") and ref.endswith((".cs", ".gd")):
                    adapters.add(ref)
    return in_scope_flows, in_scope_tasks, in_scope_plans


def _observe_referenced_wiring_objects(
    _owner, scope_doc, snapshot_root, in_scope_tasks, in_scope_flows, in_scope_plans,
    binding_objects, scenes, adapters,
):
    for bref in (scope_doc.get("authority_refs") or {}).get("binding_refs") or []:
        bpath = bref.get("path") if isinstance(bref, dict) else None
        if not isinstance(bpath, str) or not bpath:
            continue
        try:
            fp = _owner.safe_path(snapshot_root, bpath)
        except ValueError:
            continue
        if not fp.is_file():
            continue
        try:
            bdoc = _owner.codec.strict_json_loads(fp.read_bytes())
        except Exception:  # noqa: BLE001
            continue
        b_plan_id = bdoc.get("plan_id")
        b_scoped_tasks: set[int] = set()
        for tm in bdoc.get("task_mappings") or []:
            if not isinstance(tm, dict):
                continue
            tid = tm.get("task_id")
            tm_flows = set(tm.get("flow_ids") or [])
            if (type(tid) is int and tid in in_scope_tasks) or bool(tm_flows & in_scope_flows):
                if type(tid) is int:
                    b_scoped_tasks.add(tid)
        effective_tasks = in_scope_tasks | b_scoped_tasks
        binding_in_scope = bool(b_scoped_tasks) or (isinstance(b_plan_id, str) and b_plan_id in in_scope_plans)
        if not binding_in_scope:
            continue
        for obj in bdoc.get("implementation_objects") or []:
            if not isinstance(obj, dict) or obj.get("availability") != "existing":
                continue
            resp_tasks = {t for t in (obj.get("responsible_task_ids") or []) if type(t) is int and t >= 1}
            obj_flows = {f for f in (obj.get("flow_ids") or []) if isinstance(f, str) and f}
            if resp_tasks or obj_flows:
                if not (resp_tasks & effective_tasks) and not (obj_flows & in_scope_flows):
                    continue
            binding_objects.append(obj)
            tref = obj.get("target_ref")
            if isinstance(tref, dict):
                for fitem in tref.get("files") or []:
                    fpath = fitem.get("path") if isinstance(fitem, dict) else None
                    if isinstance(fpath, str):
                        if fpath.endswith(".tscn"):
                            scenes.add(fpath)
                        elif fpath.startswith("Game.Godot/") and fpath.endswith((".cs", ".gd")):
                            adapters.add(fpath)


def _collect_scoped_wiring_targets(
    _owner, snapshot_root: Path, scope_doc: dict[str, Any], manifest_doc: dict[str, Any],
    selected_flow_ids: set[str], *, is_superset: bool,
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    """Collect .tscn scenes, .cs/.gd adapters, and Stage-4 binding objects strictly in scope."""
    scenes: set[str] = set()
    adapters: set[str] = set()
    binding_objects: list[dict[str, Any]] = []

    in_scope_flows, in_scope_tasks, in_scope_plans = _collect_scope_wiring_participants(_owner,
        scope_doc, selected_flow_ids, manifest_doc, is_superset, scenes, adapters,
    )
    _observe_referenced_wiring_objects(_owner,
        scope_doc, snapshot_root, in_scope_tasks, in_scope_flows, in_scope_plans, binding_objects, scenes, adapters,
    )

    return sorted(scenes), sorted(adapters), binding_objects
