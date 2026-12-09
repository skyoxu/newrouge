"""Governed impact closure ownership uses."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _use_key(
    _owner, graph: _Graph, use: Any, default_plan: str, partition: str, authority: str,
    default_kind: str | None,
) -> str | None:
    if type(use) is str and use.strip() and default_kind:
        key = graph.node(default_kind, f"{default_plan}:{use}")
        graph.pending.append(("definition", key, partition, authority, default_plan))
        return key
    if type(use) is not dict:
        return None
    kind = use.get("kind") or default_kind
    definition_id = use.get("definition_id") or use.get("id")
    if type(kind) is not str or type(definition_id) is not str or not definition_id.strip():
        return None
    if kind == "flow":
        key = graph.node("flow", definition_id)
        graph.pending.append(("flow", key, partition, authority, default_plan))
        return key
    if kind not in _owner.DEFINITION_KINDS:
        return None
    owner_plan = use.get("owner_plan_id")
    if type(owner_plan) is not str or not owner_plan.strip():
        if "proposed_owner_key" in use:
            return None
        owner_plan = default_plan
    key = graph.node(kind, f"{owner_plan}:{definition_id}")
    graph.pending.append(("definition", key, partition, authority, default_plan))
    return key


def _link_owned(
    _owner, graph: _Graph, root: Path, ref: Any, downstream: str, kind: str, auth: str, part: str,
    stage: str, *, category: str | None, require_exists: bool,
) -> tuple[list[str], bool]:
    """Wire OwnedRef ``files[].path`` entries into the graph; invalid or missing refs expand conservatively."""
    paths, valid = _owner._owned_paths(ref)
    exists = valid
    for path in paths:
        graph.edge(graph.path_node(path, category=category), downstream, kind, auth, part)
        if not _owner._file_exists(root, path):
            exists = False
    if not valid or (require_exists and not exists):
        graph.gap(downstream, f"unresolved_{kind}", stage, auth, part, trigger="always")
    return paths, exists


def _topo_flow_node(_owner, end: Any, fid: str) -> str:
    flow_id = end.get("flow_id") if type(end) is dict else None
    node_id = end.get("node_id") if type(end) is dict else None
    flow_id = flow_id if type(flow_id) is str and flow_id.strip() else fid
    node_id = node_id if type(node_id) is str and node_id.strip() else "*"
    return f"flow:{flow_id}#{node_id}"
