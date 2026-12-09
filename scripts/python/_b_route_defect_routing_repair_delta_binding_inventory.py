"""Defect routing repair delta binding inventory."""

from __future__ import annotations

from typing import Any


def _load_repair_delta_binding_index(_owner, state):
    state.existing_tasks_index: list[dict[str, Any]] = []
    state.binding_task_map: dict[int, dict[str, Any]] = {}
    state.all_binding_paths: list[str] = []

    def _add_binding_path(raw_bp: str) -> None:
        nbp = _owner._norm_rel(raw_bp)
        if nbp and nbp not in state.all_binding_paths:
            state.all_binding_paths.append(nbp)

    if isinstance(state.gate_res, dict):
        for bref in state.gate_res.get("binding_refs") or []:
            if isinstance(bref, dict) and bref.get("path"):
                _add_binding_path(str(bref["path"]))

    catalog_doc = _owner.ch6_recovery._safe_read_json(state.root_path / _owner.records.BASE / "catalog.v1.json")
    if isinstance(catalog_doc, dict):
        for shead in catalog_doc.get("scope_heads") or []:
            if not isinstance(shead, dict):
                continue
            for bref in shead.get("binding_refs") or []:
                if isinstance(bref, dict) and bref.get("path"):
                    _add_binding_path(str(bref["path"]))
    if not state.all_binding_paths:
        bdir = state.root_path / _owner.records.BASE / "bindings"
        if bdir.is_dir():
            for bf in sorted(bdir.glob("*.json")):
                _add_binding_path(bf.relative_to(state.root_path).as_posix())

    for bpath in state.all_binding_paths:
        bdoc = _owner.ch6_recovery._safe_read_json(state.root_path / bpath)
        if not isinstance(bdoc, dict):
            continue
        for frow in bdoc.get("flows") or []:
            if isinstance(frow, dict) and frow.get("flow_id"):
                state.known_flows.add(str(frow["flow_id"]))
        for ob in bdoc.get("obligations") or []:
            if isinstance(ob, dict):
                for fid in ob.get("flow_ids") or []:
                    if str(fid).strip():
                        state.known_flows.add(str(fid).strip())
        for trow in list(bdoc.get("task_mappings") or []) + list(bdoc.get("task_bindings") or bdoc.get("tasks") or []):
            if isinstance(trow, dict) and trow.get("task_id") is not None:
                try:
                    btid = int(trow["task_id"])
                except (TypeError, ValueError):
                    continue
                entry = state.binding_task_map.setdefault(
                    btid,
                    {"flow_ids": set(), "requirement_ids": set(), "part_kinds": set(), "roles": set()},
                )
                for fid in trow.get("flow_ids") or []:
                    if str(fid).strip():
                        entry["flow_ids"].add(str(fid).strip())
                        state.known_flows.add(str(fid).strip())
                for rid in trow.get("requirement_ids") or []:
                    if str(rid).strip():
                        entry["requirement_ids"].add(str(rid).strip())
                for pk in trow.get("part_kinds") or []:
                    if str(pk).strip():
                        entry["part_kinds"].add(str(pk).strip())
                for rval in trow.get("roles") or []:
                    if str(rval).strip():
                        entry["roles"].add(str(rval).strip())
                if trow.get("role") and str(trow["role"]).strip():
                    entry["roles"].add(str(trow["role"]).strip())


def _load_repair_existing_task_index(_owner, state):
    seen_indexed_tids: set[int] = set()
    for view_key, row in state.triplet_info.get("all_views") or []:
        tmid = row.get("taskmaster_id")
        try:
            tmid_int = int(tmid)
        except (TypeError, ValueError):
            continue
        seen_indexed_tids.add(tmid_int)
        bmeta = state.binding_task_map.get(tmid_int, {})
        mstatus = str((state.master_by_id.get(tmid_int) or {}).get("status") or row.get("status") or "").strip().lower()
        title_text = str(row.get("title") or (state.master_by_id.get(tmid_int) or {}).get("title") or "")
        acc_text = " ".join(str(x) for x in (row.get("acceptance") or []))
        state.existing_tasks_index.append(
            {
                "task_id": tmid_int,
                "view": view_key,
                "status": mstatus,
                "title": title_text,
                "tokens": _owner._meaningful_tokens(title_text + " " + acc_text),
                "title_tokens": _owner._meaningful_tokens(title_text),
                "flow_ids": set(bmeta.get("flow_ids") or set()),
                "requirement_ids": set(bmeta.get("requirement_ids") or set()),
                "part_kinds": set(bmeta.get("part_kinds") or set()),
                "roles": set(bmeta.get("roles") or set()),
            }
        )
    for mid_int, mrow in sorted(state.master_by_id.items()):
        if mid_int in seen_indexed_tids:
            continue
        bmeta = state.binding_task_map.get(mid_int, {})
        title_text = str(mrow.get("title") or "")
        details_text = str(mrow.get("details") or "")
        state.existing_tasks_index.append(
            {
                "task_id": mid_int,
                "view": "master",
                "status": str(mrow.get("status") or "").strip().lower(),
                "title": title_text,
                "tokens": _owner._meaningful_tokens(title_text + " " + details_text),
                "title_tokens": _owner._meaningful_tokens(title_text),
                "flow_ids": set(bmeta.get("flow_ids") or set()),
                "requirement_ids": set(bmeta.get("requirement_ids") or set()),
                "part_kinds": set(bmeta.get("part_kinds") or set()),
                "roles": set(bmeta.get("roles") or set()),
            }
        )

    state.all_existing_reqs: set[str] = set()
    for e_item in state.existing_tasks_index:
        state.all_existing_reqs.update(e_item["requirement_ids"])
