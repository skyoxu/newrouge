"""Segmented candidates candidate use edges."""

from __future__ import annotations


def _edges(_owner, values, *, include_declared):
    """Derive actual logical/graph use closure, not a caller-provided mask."""
    definitions, requirements = {}, {}
    for sid, row in values.items():
        target, value = row["slot"]["target"], row["value"]
        if target.startswith("definitions."):
            kind = {"flows": "flow", "commands": "command", "states": "state"}[target.split(".")[1]]
            for obj in value:
                definitions.setdefault((kind, obj["id"]), set()).add(sid)
        elif target == "requirements":
            for obj in value:
                requirements.setdefault(obj["requirement_id"], set()).add(sid)
    adjacency = {sid: set(row["slot"]["dependency_slot_ids"]) if include_declared else set() for sid, row in values.items()}
    for sid, row in values.items():
        for obj in _owner.candidate.walk(row["value"]):
            kind, did = obj.get("kind"), obj.get("definition_id")
            if kind in {"flow", "command", "state"} and type(did) is str:
                adjacency[sid].update(definitions.get((kind, did), set()))
            fid = obj.get("flow_id")
            if type(fid) is str:
                adjacency[sid].update(definitions.get(("flow", fid), set()))
            rids = obj.get("requirement_ids", [])
            if type(rids) is list:
                for rid in rids:
                    adjacency[sid].update(requirements.get(rid, set()))
            rid = obj.get("requirement_id")
            if type(rid) is str:
                adjacency[sid].update(requirements.get(rid, set()))
        adjacency[sid].discard(sid)
    return adjacency


def _closed_slots(_owner, values, seeds):
    core = _owner._core()
    edges = _owner._edges(values)
    seen, pending = set(seeds), list(seeds)
    while pending:
        sid = pending.pop()
        core._require(sid in values, "candidate_closure.unknown_slot")
        for dependency in edges[sid]:
            if dependency not in seen:
                seen.add(dependency)
                pending.append(dependency)
    return [sid for sid in values if sid in seen]
