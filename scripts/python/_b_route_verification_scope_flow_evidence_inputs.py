"""Verification scope flow evidence inputs."""

from __future__ import annotations

from typing import Any


def _referenced_definitions(_owner, ctx: _Ctx, pid: str, flow: dict) -> list[list[Any]]:
    refs: set[tuple[str, str, str]] = set()

    def add(use: Any, default_kind: str | None = None) -> None:
        if type(use) is str and use.strip() and default_kind:
            refs.add((pid, default_kind, use))
        elif type(use) is dict:
            kind = use.get("kind") or default_kind
            ident = use.get("definition_id") or use.get("id")
            owner = use.get("owner_plan_id") if type(use.get("owner_plan_id")) is str else pid
            if kind in _owner.DEFINITION_FIELDS and type(ident) is str and ident.strip():
                refs.add((owner, kind, ident))

    for rule in flow.get("rule_ids") or []:
        add(rule, "rule")
    for use in list(flow.get("rule_uses") or []):
        add(use, "rule")
    for use in list(flow.get("state_owners") or []):
        add(use)
    graph = flow.get("graph") if type(flow.get("graph")) is dict else {}
    for node in graph.get("nodes") or []:
        if type(node) is dict:
            for use in [node.get("owner")] + list(node.get("command_uses") or []) + list(node.get("state_uses") or []):
                add(use)
    for link in list(graph.get("edges") or []) + list(flow.get("handoffs") or []):
        if type(link) is dict:
            for use in [link.get("owner")] + list(link.get("state_uses") or []) + list(link.get("command_uses") or []):
                add(use)
    result = []
    for owner, kind, ident in sorted(refs):
        plan = ctx.plans.get(owner)
        found = None
        if plan is not None:
            definitions = plan["doc"].get("definitions") if type(plan["doc"].get("definitions")) is dict else {}
            for item in definitions.get(_owner.DEFINITION_FIELDS[kind]) or []:
                if type(item) is dict and item.get("id") == ident:
                    found = item
                    break
        result.append([owner, kind, ident, found])
    return result


def _gd_helpers(_owner, ctx: _Ctx, rels: set[str]) -> set[str]:
    """Return GDScript preload/load helper files referenced by the given .gd files (one level deep)."""
    found: set[str] = set()
    for rel in sorted(rels):
        if not rel.endswith(".gd") or not ctx.exists(rel):
            continue
        try:
            raw = _owner.closure._read_bytes(ctx.root, rel)
        except _owner.codec.CodecError:
            continue
        for match in _owner.GD_LOAD_RE.finditer((raw or b"").decode("utf-8", "replace")):
            path = _owner.closure._try_path(match.group(1))
            if path:
                found.add(path)
    return found - rels


def _flow_evidence(_owner, ctx: _Ctx, index: _Index, fid: str) -> str:
    if fid in ctx.flow_evidence_cache:
        return ctx.flow_evidence_cache[fid]
    info = index.flows.get(fid)
    owner = index.plan_flow_owner.get(fid)
    files = set(info["files"]) if info else set()
    test_files = {_owner.closure._try_path(e["doc"].get("path")) for t in (info["test_ids"] if info else ())
                  for e in index.tests.get(t, [])} - {None}
    helpers = _owner._gd_helpers(ctx, files | test_files)
    flow_tasks = set(info["task_ids"] if info else ()) | index.mapping_tasks_by_flow.get(fid, set())
    flow_plans = index.flow_plans.get(fid, set())
    impls = sorted(([i["plan_id"], i["doc"], {p: ctx.file_digest(p) for p in i["target_paths"]}]
                    for i in index.impl_objects if i["plan_id"] in flow_plans and set(i["responsible"]) & flow_tasks),
                   key=_owner.closure._dumps)
    pieces = {
        "flow_id": fid,
        "manifest_entries": sorted(([e["manifest"], e["doc"]] for e in info["entries"]), key=_owner.closure._dumps)
        if info else [],
        "files": {p: ctx.file_digest(p) for p in sorted(files)},
        "helper_files": {p: ctx.file_digest(p) for p in sorted(helpers)},
        "implementation_objects": impls,
        "plan_definition": [owner[0], owner[1]] if owner else None,
        "referenced_definitions": _owner._referenced_definitions(ctx, owner[0], owner[1]) if owner else [],
        "binding_mappings": sorted(
            ([b["plan_id"], m] for b in ctx.bindings.values() for m in b["doc"].get("task_mappings") or []
             if type(m) is dict and fid in _owner.closure._str_ids(m.get("flow_ids"))), key=_owner.closure._dumps),
        "binding_obligations": sorted(
            ([o["plan_id"], o["doc"]] for o in index.binding_obligations if fid in o["flow_ids"]), key=_owner.closure._dumps),
    }
    ctx.flow_evidence_cache[fid] = _owner.codec.canonical_digest(pieces)
    return ctx.flow_evidence_cache[fid]
