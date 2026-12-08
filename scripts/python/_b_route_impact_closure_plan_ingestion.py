"""Governed impact closure plan ingestion."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_impact_closure_binding_obligations as _binding_obligations
import _b_route_impact_closure_plan_requirements as _plan_requirements
import _b_route_impact_closure_plan_verification as _plan_verification


def _process_plan(_owner, graph: _Graph, root: Path, pid: str, rev: Any, doc: dict, rel: str) -> None:
    part = f"plan:{pid}"
    auth = f"plan:{pid}@{rev}"
    plan_key = graph.node("plan", pid, partition=part, authority=auth)
    graph.owner(plan_key, pid, "plan", pid, rev)

    def req(rid: str) -> str:
        return graph.node("requirement", rid)

    def flow_ref(fid: str) -> str:
        key = graph.node("flow", fid)
        graph.pending.append(("flow", key, part, auth, pid))
        return key

    def req_flow(rk: str, fk: str, kind: str) -> None:
        graph.edge(rk, fk, kind, auth, part)
        graph.edge(fk, rk, "flow_requirement", auth, part)
        graph.nodes[rk]["links"].add(fk)

    _plan_requirements._link_plan_requirements(_owner, graph, root, pid, rev, doc, part, auth, plan_key, req)

    definitions = doc.get("definitions") if type(doc.get("definitions")) is dict else {}
    _plan_requirements._link_plan_definitions(_owner, graph, pid, rev, definitions, part, auth, plan_key, req, flow_ref)
    _plan_requirements._link_plan_flows(_owner, graph, pid, rev, definitions, part, auth, plan_key, req, flow_ref, req_flow)
    _plan_verification._link_plan_verification(_owner, graph, root, pid, doc, part, auth, plan_key, req, flow_ref, req_flow)
    _plan_verification._link_plan_evidence(_owner, graph, root, doc, part, auth, plan_key, req, flow_ref, req_flow)


def _flow_link(_owner, graph: _Graph, link: Any, fid: str, pid: str, part: str, auth: str, kind: str) -> None:
    if type(link) is not dict:
        return
    ends = []
    for side in ("from", "to"):
        end = link.get(side)
        flow_id = end.get("flow_id") if type(end) is dict else None
        ends.append(flow_id if type(flow_id) is str and flow_id.strip() else fid)
    upstream = graph.node("flow", ends[0])
    downstream = graph.node("flow", ends[1])
    for key in (upstream, downstream):
        graph.pending.append(("flow", key, part, auth, pid))
    graph.topo_edge(_owner._topo_flow_node(link.get("from"), fid), _owner._topo_flow_node(link.get("to"), fid))
    if upstream != downstream:
        graph.edge(upstream, downstream, kind, auth, part)
    for use in [link.get("owner")] + list(link.get("state_uses") or []) + list(link.get("command_uses") or []):
        used = _owner._use_key(graph, use, pid, part, auth)
        if used:
            for key in sorted({upstream, downstream}):
                if used != key:
                    graph.edge(used, key, kind + "_owner", auth, part)


def _other_verification(_owner, graph: _Graph, root: Path, ref: Any, part: str, auth: str) -> str | None:
    if type(ref) is not dict or type(ref.get("ref")) is not str or not ref["ref"].strip():
        return None
    ov = graph.node("other_verification", ref["ref"], partition=part, authority=auth)
    _paths, exists = _owner._link_owned(graph, root, ref, ov, "other_verification_ref", auth, part, "5",
                                 category="other_verification")
    if exists:
        graph.nodes[ov]["flags"].add("files_exist")
    return ov


def _process_binding(_owner, graph: _Graph, root: Path, pid: str, doc: dict, rel: str, manifest_set: set[str]) -> str:
    part = f"plan:{pid}"
    stage = doc.get("stage") if type(doc.get("stage")) is str else "unknown"
    brev = doc.get("binding_revision")
    auth = f"binding:{pid}:{stage}@{brev}"
    plan_key = graph.node("plan", pid, partition=part)

    def flow_ref(fid: str) -> str:
        key = graph.node("flow", fid)
        graph.pending.append(("flow", key, part, auth, pid))
        return key

    _binding_obligations._link_binding_mappings(_owner, graph, root, pid, doc, part, stage, brev, auth, plan_key, flow_ref)
    _binding_obligations._link_binding_obligations(_owner, graph, root, pid, doc, part, stage, brev, auth, flow_ref)
    for ref in doc.get("manifest_refs") or []:
        paths, valid = _owner._owned_paths(ref)
        if not valid:
            graph.gap(plan_key, "unresolved_manifest_ref", "5", auth, part, trigger="always")
        manifest_set.update(paths)
    for ref in doc.get("other_verification_refs") or []:
        ov = _owner._other_verification(graph, root, ref, part, auth)
        if ov:
            graph.edge(ov, plan_key, "other_verification_plan", auth, part)
        else:
            graph.gap(plan_key, "unresolved_other_verification_ref", "5", auth, part, trigger="always")
    return stage
