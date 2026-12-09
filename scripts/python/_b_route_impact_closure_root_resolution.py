"""Governed impact closure root resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _parse_root(_owner, root: Path, raw: Any) -> dict[str, str]:
    if type(raw) is dict:
        if set(raw) - {"kind", "id"} or type(raw.get("kind")) is not str or type(raw.get("id")) is not str:
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "change root object with exactly kind and id", raw)
        prefix, rest = raw["kind"], raw["id"]
        if prefix not in _owner.ROOT_ALIASES:
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ENUM, sorted(_owner.ROOT_ALIASES), prefix)
    elif type(raw) is str and raw.strip():
        if raw != raw.strip():
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "unpadded change root", raw)
        prefix, sep, rest = raw.partition(":")
        if not sep or prefix not in _owner.ROOT_ALIASES:
            prefix, rest = "path", raw
    else:
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "nonempty change root string or object", type(raw).__name__)
    kind = _owner.ROOT_ALIASES[prefix]
    if kind in _owner.PATH_KINDS:
        rel = _owner._normalize_rel(rest)
        _owner._safe_target(root, rel)
        if kind != "path" and _owner._classify_path(rel) != kind:
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"{kind} change root matching path classification",
                       {"path": rel, "classified_as": _owner._classify_path(rel)})
        return {"kind": kind, "id": rel}
    if kind == "task":
        if type(rest) is not str or not _owner.TASK_ID_RE.fullmatch(rest):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "strict ASCII positive integer task id", rest)
        return {"kind": kind, "id": str(_owner.codec.validate_task_id(int(rest)))}
    if kind in _owner.DEFINITION_KINDS or kind in _owner.LOCAL_ID_KINDS:
        parts = rest.split(":")
        if len(parts) > 2 or not all(_owner.IDENT_RE.fullmatch(p) for p in parts):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "<id> or <plan_id>:<id> reference", rest)
        return {"kind": kind, "id": rest}
    _owner.codec.validate_business_id(rest)
    if not _owner.LOOSE_IDENT_RE.fullmatch(rest) or ".." in rest.split("/"):
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"portable {kind} identifier", rest)
    return {"kind": kind, "id": rest}


def _resolve_root(_owner, graph: _Graph, root: Path, parsed: dict[str, str]) -> tuple[list[str], dict | None]:
    kind, ident = parsed["kind"], parsed["id"]
    display = f"{kind}:{ident}"
    keys: list[str] = []
    if kind in _owner.PATH_KINDS:
        key = graph.path_index.get(ident)
        if key is not None and graph.adj.get(key):
            keys = [key]
    elif kind in _owner.DEFINITION_KINDS or kind in _owner.LOCAL_ID_KINDS:
        if ":" in ident:
            key = f"{kind}:{ident}"
            if key in graph.nodes:
                keys = [key]
        else:
            keys = sorted(graph.local_index.get((kind, ident), set()))
        keys = [k for k in keys if kind not in _owner.DEFINITION_KINDS or "defined" in graph.nodes[k]["flags"]]
    else:
        key = f"{kind}:{ident}"
        if key in graph.nodes:
            keys = [key]
    if keys:
        return keys, None
    if kind in _owner.PATH_KINDS:
        reason = "unmapped_change_root" if _owner._file_exists(root, ident) else "unresolvable_change_root"
        stage = "4"
    else:
        reason = "unresolvable_change_root"
        stage = {"task": "3C", "test": "5", "obligation": "5", "implementation_object": "4", "part": "4"}.get(kind, "3B")
    return [], {"entity": display, "reason": reason, "owning_stage": stage, "authority_ref": None,
                "partition_key": "governance", "scope": "global"}


def _bfs(_owner, graph: _Graph, seeds: list[str]) -> dict[str, tuple[str | None, str | None, str | None]]:
    """Cycle-safe BFS: accounting-only nodes are reported but only follow sink edges one hop."""
    parents: dict[str, tuple[str | None, str | None, str | None]] = {}
    mode: dict[str, str] = {}
    queue: deque[str] = _owner.deque()
    for seed in seeds:
        if seed not in parents:
            parents[seed] = (None, None, None)
            mode[seed] = "full"
            queue.append(seed)
    while queue:
        node = queue.popleft()
        current = mode[node]
        if current == "sink":
            continue
        for target in sorted(graph.adj[node]):
            entries = sorted(graph.adj[node][target])
            if current == "accounting":
                entries = [e for e in entries if e[0] in _owner.ACCOUNTING_FOLLOW]
                if not entries:
                    continue
                new_mode, chosen = "sink", entries[0]
            else:
                full = [e for e in entries if e[0] not in _owner.ACCOUNTING_EDGES]
                new_mode, chosen = ("full", full[0]) if full else ("accounting", entries[0])
            previous = mode.get(target)
            rank = {"sink": 0, "accounting": 1, "full": 2}
            if previous is None or rank[new_mode] > rank[previous]:
                if previous is None:
                    parents[target] = (node, chosen[0], chosen[1])
                mode[target] = new_mode
                queue.append(target)
    return parents


def _path_to(_owner, parents: dict, key: str) -> list[dict[str, Any]]:
    chain = []
    seen: set[str] = set()
    current: str | None = key
    while current is not None and current not in seen:
        seen.add(current)
        parent, edge_kind, authority = parents[current]
        chain.append({"node": current, "via_edge": edge_kind, "authority": authority})
        current = parent
    chain.reverse()
    return chain


def _expansion_seeds(_owner, graph: _Graph, scope: str) -> list[str]:
    if scope == "global":
        return sorted(k for k, rec in graph.nodes.items() if rec["kind"] in _owner.REPORTED_KINDS)
    return sorted(k for k, rec in graph.nodes.items()
                  if scope in rec["partitions"] and (rec["kind"] in _owner.REPORTED_KINDS or rec["kind"] in _owner.DEFINITION_KINDS))


def _cycle_witnesses(_owner, graph: _Graph, reached: dict[str, Any]) -> list[dict[str, Any]]:
    """Genuine directed cycles over Flow node topology, cross-Flow handoffs, Task and prior-Requirement edges."""
    topo = {key: set(value) for key, value in graph.topo.items()}
    result = []
    for component in _owner.components(topo):
        nodes = sorted(component)
        if len(nodes) == 1 and nodes[0] not in topo[nodes[0]]:
            continue
        entities = sorted({node.split("#", 1)[0] for node in nodes})
        if not any(entity in reached for entity in entities):
            continue
        result.append({"nodes": entities, "topology_nodes": nodes, "size": len(nodes),
                       "kinds": sorted({entity.split(":", 1)[0] for entity in entities}),
                       "classification": "governed_cycle_terminated"})
    result.sort(key=lambda c: (c["nodes"], c["topology_nodes"]))
    return result
