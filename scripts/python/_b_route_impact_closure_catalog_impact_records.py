"""Governed impact closure catalog impact records."""

from __future__ import annotations


def _index_impact_catalog(_owner, graph, root):
    catalog_plans: dict[str, dict[str, list]] = {}
    catalog = _owner._load_catalog(graph, root)
    if catalog is not None:
        for head in catalog.get("scope_heads") or []:
            if type(head) is not dict:
                continue
            for field in ("plan_refs", "binding_refs"):
                for ref in head.get(field) or []:
                    if type(ref) is dict and type(ref.get("entity_id")) is str:
                        slot = catalog_plans.setdefault(ref["entity_id"], {"plan_refs": [], "binding_refs": [],
                                                                           "definition_owners": [], "task_index": []})
                        if ref not in slot[field]:
                            slot[field].append(ref)
        for row in catalog.get("definition_owners") or []:
            pref = row.get("plan_ref") if type(row) is dict else None
            if type(pref) is not dict or type(pref.get("entity_id")) is not str:
                continue
            if type(row.get("kind")) is str and type(row.get("definition_id")) is str:
                graph.def_owners[(row["kind"], row["definition_id"])] = (pref["entity_id"], pref.get("revision"))
            if pref["entity_id"] in catalog_plans:
                catalog_plans[pref["entity_id"]]["definition_owners"].append(row)
        for row in catalog.get("task_index") or []:
            if type(row) is not dict:
                continue
            for pref in row.get("plan_refs") or []:
                if type(pref) is dict and pref.get("entity_id") in catalog_plans:
                    catalog_plans[pref["entity_id"]]["task_index"].append(row)
        header = {k: catalog.get(k) for k in ("schema_version", "catalog_id", "policy_ref", "origins_ref")}
    else:
        header = {"unavailable": _owner.CATALOG_PATH}
    graph.add_input("catalog_header", f"{_owner.CATALOG_PATH}#governance", ["governance"], _owner._canonical_bytes(header),
                    header, "catalog_structure_without_revision")
    for pid in sorted(catalog_plans):
        fragment = catalog_plans[pid]
        normalized = {key: sorted(value, key=_owner._dumps) for key, value in fragment.items()}
        graph.add_input("catalog_entry", f"{_owner.CATALOG_PATH}#plan:{pid}", [f"plan:{pid}"],
                        _owner._canonical_bytes(normalized), normalized, "catalog_plan_entry")
    return catalog_plans


def _load_impact_catalog_records(_owner, graph, root, catalog_plans, selected, manifest_set):
    for pid in selected:
        info = catalog_plans[pid]
        part = f"plan:{pid}"
        graph.plans[pid] = {"stages": set(), "revision": None, "path": None}
        refs = sorted(info["plan_refs"], key=_owner._ref_sort_key)
        plan_rel = _owner._try_path(refs[-1].get("path")) if refs else None
        plan_doc = None
        if plan_rel:
            try:
                plan_loaded = _owner._read_json(root, plan_rel)
            except _owner.codec.CodecError:
                plan_loaded = None
            if plan_loaded is not None and type(plan_loaded[0]) is dict:
                plan_doc, plan_raw = plan_loaded
                graph.add_input("plan", plan_rel, [part], plan_raw, plan_doc, "canonical_json")
        if plan_doc is None:
            graph.node("plan", pid, partition=part)
            graph.gap(f"plan:{pid}", "plan_unreadable", "3B", plan_rel or _owner.CATALOG_PATH, part, trigger="always")
        else:
            rev = plan_doc.get("revision")
            graph.plans[pid].update(revision=rev, path=plan_rel)
            _owner._process_plan(graph, root, pid, rev, plan_doc, plan_rel)
        for ref in sorted(info["binding_refs"], key=_owner._ref_sort_key):
            binding_rel = _owner._try_path(ref.get("path"))
            binding_loaded = None
            if binding_rel:
                try:
                    binding_loaded = _owner._read_json(root, binding_rel)
                except _owner.codec.CodecError:
                    binding_loaded = None
            if binding_loaded is None or type(binding_loaded[0]) is not dict:
                graph.gap(f"plan:{pid}", "binding_unreadable", "4", binding_rel or _owner.CATALOG_PATH, part, trigger="always")
                continue
            binding_doc, binding_raw = binding_loaded
            graph.add_input("binding", binding_rel, [part], binding_raw, binding_doc, "canonical_json")
            stage = _owner._process_binding(graph, root, pid, binding_doc, binding_rel, manifest_set)
            graph.plans[pid]["stages"].add(stage)
        if "5" not in graph.plans[pid]["stages"]:
            graph.gap(f"plan:{pid}", "missing_stage5_binding", "5", _owner.CATALOG_PATH, part, trigger="always")


def _load_impact_manifests(_owner, graph, root, manifest_set):
    discovered, _dirs, safe = _owner._safe_listdir(root, _owner.MANIFEST_DIR)
    if not safe:
        graph.gap(f"manifest_dir:{_owner.MANIFEST_DIR}", "manifest_dir_unsafe", "5", _owner.MANIFEST_DIR, "governance",
                  trigger="always")
    candidates = {f"{_owner.MANIFEST_DIR}/{name}" for name in discovered if name.endswith(".json")} | manifest_set
    for rel in sorted(candidates):
        try:
            manifest_loaded = _owner._read_json(root, rel)
        except _owner.codec.CodecError:
            manifest_loaded = None
        if manifest_loaded is None or type(manifest_loaded[0]) is not dict \
                or manifest_loaded[0].get("schema_version") != _owner.MVG_SCHEMA:
            graph.gap(f"manifest:{rel}", "manifest_unreadable", "5", rel, "governance", trigger="always")
            continue
        _owner._process_manifest(graph, root, rel, manifest_loaded[0], manifest_loaded[1])
