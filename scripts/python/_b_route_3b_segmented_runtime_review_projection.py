"""Project proposal details for the active review segment."""

from __future__ import annotations


def _reopen_flows(flows, directive_tokens):
    reopen_matched_flow_ids = set()
    if directive_tokens:
        for fl in flows:
            fid = fl.get("id")
            f_reqs = set(fl.get("requirement_ids", []))
            if (isinstance(fid, str) and fid in directive_tokens) or bool(f_reqs & directive_tokens):
                if isinstance(fid, str):
                    reopen_matched_flow_ids.add(fid)
        if not reopen_matched_flow_ids and len(flows) <= 16:
            reopen_matched_flow_ids = {
                fl["id"] for fl in flows if isinstance(fl.get("id"), str)
            }
    return reopen_matched_flow_ids



def _scope_flow(m, fl, flows, level, targeted_flow_ids, targeted_flow_aspects, targeted_req_ids, reopen_matched_flow_ids):
    fid = fl.get("id")
    f_reqs = set(fl.get("requirement_ids", []))
    if level == 1:
        if (
            fid in targeted_flow_ids
            or fid in reopen_matched_flow_ids
            or (targeted_req_ids and (f_reqs & targeted_req_ids) and len(flows) <= 8)
        ):
            return fl
        else:
            stub = {
                "id": fid,
                "requirement_ids": list(fl.get("requirement_ids", [])),
                "flow_sha256": m.canonical_sha(fl),
            }
            if "proposed_owner_key" in fl:
                stub["proposed_owner_key"] = fl["proposed_owner_key"]
            return stub
    if fid in targeted_flow_ids or fid in reopen_matched_flow_ids:
        return _keep_scoped_flow(m, fl, fid, level, targeted_flow_aspects, reopen_matched_flow_ids)
    stub = {
        "id": fid,
        "requirement_ids": list(fl.get("requirement_ids", [])),
        "flow_sha256": m.canonical_sha(fl),
    }
    for k in (
        "proposed_owner_key",
        "capability_ids",
        "source_block_ids",
        "entry_condition",
        "observable_result",
    ):
        if k in fl:
            stub[k] = m.deepcopy(fl[k])
    return stub



def _keep_scoped_flow(m, fl, fid, level, targeted_flow_aspects, reopen_matched_flow_ids):
    fl_orig_sha = m.canonical_sha(fl)
    fl_out = m.deepcopy(fl)
    aspects = targeted_flow_aspects.get(fid, set())
    if fid not in reopen_matched_flow_ids:
        if "graph" not in aspects and isinstance(fl_out.get("graph"), dict):
            g = fl_out["graph"]
            fl_out["graph"] = {
                "nodes_count": len(g.get("nodes", [])),
                "edges_count": len(g.get("edges", [])),
                "boundaries": m.deepcopy(g.get("boundaries", [])),
                "loops": m.deepcopy(g.get("loops", [])),
                "graph_sha256": m.canonical_sha(g),
            }
        if "graph" in aspects:
            if "parts" not in aspects and isinstance(fl_out.get("parts"), list):
                fl_out["parts"] = [
                    {
                        "kind": p.get("kind"),
                        "applicability": p.get("applicability"),
                        "part_sha256": m.canonical_sha(p),
                    }
                    for p in fl_out["parts"]
                ]
            if "branches" not in aspects and isinstance(fl_out.get("branches"), list):
                fl_out["branches"] = [
                    {
                        "kind": b.get("kind"),
                        "applicability": b.get("applicability"),
                        "boundary_ids": m.deepcopy(b.get("boundary_ids", [])),
                        "branch_sha256": m.canonical_sha(b),
                    }
                    for b in fl_out["branches"]
                ]
    if level >= 3:
        whole_flow = not aspects
        if whole_flow:
            aspects = {
                k
                for k in fl_out
                if k not in ("id", "proposed_owner_key", "requirement_ids")
            }
        l3_fl = {
            "id": fid,
            "flow_sha256": fl_orig_sha,
        }
        if "proposed_owner_key" in fl:
            l3_fl["proposed_owner_key"] = fl["proposed_owner_key"]
        if "requirement_ids" in fl:
            l3_fl["requirement_ids"] = list(fl["requirement_ids"])
        for asp in sorted(aspects):
            if asp in fl_out:
                l3_fl[asp] = fl_out[asp]
        if isinstance(l3_fl.get("graph"), dict) and "graph" in aspects:
            l3_fl["graph"] = m._trim_graph_to_budget(
                l3_fl["graph"], max_bytes=32_000 if whole_flow else 40_000
            )
        fl_out = l3_fl
    return fl_out



def _scope_requirement_tables(m, content, seg_obs, seg_sources, flows, targeted_flow_ids, targeted_req_ids, reopen_matched_flow_ids):
    req_tables = (
        "requirements",
        "requirement_verification",
        "coverage_table",
        "requirement_route_memberships",
        "applicability",
    )
    source_obs_keys = {
        ob["target"][1]
        for ob in seg_obs
        if isinstance(ob.get("target"), list)
        and len(ob["target"]) >= 2
        and ob["target"][0] == "source"
    }
    source_block_ids_needed = (
        {
            s["block_id"]
            for s in (seg_sources or [])
            if s.get("id") in source_obs_keys and isinstance(s.get("block_id"), str)
        }
        if source_obs_keys
        else set()
    )
    req_rows = content.get("requirements")
    source_req_ids = (
        {
            r["requirement_id"]
            for r in req_rows
            if isinstance(r, dict)
            and isinstance(r.get("requirement_id"), str)
            and (set(r.get("source_block_ids", [])) & source_block_ids_needed)
        }
        if (source_block_ids_needed and isinstance(req_rows, list))
        else set()
    )
    keep_req_ids = targeted_req_ids if targeted_req_ids else source_req_ids
    if targeted_req_ids and source_req_ids:
        keep_req_ids = targeted_req_ids | source_req_ids
    if not keep_req_ids and isinstance(flows, list):
        keep_req_ids = {
            rid
            for fl in flows
            if isinstance(fl, dict)
            and (fl.get("id") in targeted_flow_ids or fl.get("id") in reopen_matched_flow_ids)
            for rid in (fl.get("requirement_ids") or [])
            if isinstance(rid, str)
        }
    omitted_digests: dict[str, dict] = {}
    for sec in req_tables:
        rows = content.get(sec)
        if not isinstance(rows, list):
            continue
        filtered = [
            row
            for row in rows
            if not isinstance(row, dict)
            or "requirement_id" not in row
            or row.get("requirement_id") in keep_req_ids
        ]
        if len(filtered) != len(rows):
            omitted_digests[sec] = {
                "total_count": len(rows),
                "sha256": m.canonical_sha(rows),
            }
            content[sec] = filtered
    if omitted_digests:
        content["omitted_requirement_table_digests"] = omitted_digests


def _collect_directive_strings(m, value, out: set[str] | None = None) -> set[str]:
    if out is None:
        out = set()
    if isinstance(value, str):
        if value:
            out.add(value)
    elif isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str) and k:
                out.add(k)
            m._collect_directive_strings(v, out)
    elif isinstance(value, list):
        for item in value:
            m._collect_directive_strings(item, out)
    return out


def _scoped_review_prior(m,
    prior_projection: dict | None, issue: dict | None = None, *, level: int = 2
) -> dict | None:
    """Compact prior_candidate projection for Stage 5 review at level >= 2."""
    del issue
    if prior_projection is None or level <= 0:
        return prior_projection
    if level < 2:
        return prior_projection
    return {
        "schema_version": prior_projection["schema_version"],
        "input_stage": prior_projection["input_stage"],
        "input_identity": prior_projection["input_identity"],
        "proposal_sha256": prior_projection["proposal_sha256"],
        "provenance_summary": m.deepcopy(prior_projection["provenance_summary"]),
        "content_sha256": m.canonical_sha(prior_projection["content"]),
        "compact_review_prior": True,
    }


def _scoped_review_proposal(m,
    proposal_proj: dict,
    seg_obs: list[dict],
    *,
    directive: dict | None = None,
    level: int = 1,
    seg_sources: list[dict] | None = None,
) -> dict:
    """Keep targeted obligation bodies and digest stubs elsewhere according to projection level."""
    if level <= 0:
        return proposal_proj
    targeted_flow_ids = {
        ob["target"][1]
        for ob in seg_obs
        if isinstance(ob.get("target"), list)
        and len(ob["target"]) >= 2
        and ob["target"][0] in ("flow", "flow_branch", "flow_part")
    }
    targeted_flow_aspects: dict[str, set[str]] = {}
    for ob in seg_obs:
        tgt = ob.get("target")
        if not isinstance(tgt, list) or len(tgt) < 2:
            continue
        kind, fid = tgt[0], tgt[1]
        if kind == "flow" and len(tgt) >= 3 and isinstance(tgt[2], str):
            targeted_flow_aspects.setdefault(fid, set()).add(tgt[2])
        elif kind == "flow_part":
            targeted_flow_aspects.setdefault(fid, set()).add("parts")
        elif kind == "flow_branch":
            targeted_flow_aspects.setdefault(fid, set()).add("branches")

    targeted_req_ids = {
        ob["target"][1]
        for ob in seg_obs
        if isinstance(ob.get("target"), list)
        and len(ob["target"]) >= 2
        and ob["target"][0] == "requirement"
    }
    directive_tokens = m._collect_directive_strings(directive) if directive is not None else set()
    out = m.deepcopy(proposal_proj)
    content = out.get("content", {})
    defs = content.get("definitions") if isinstance(content.get("definitions"), dict) else content
    flows = defs.get("flows")
    if isinstance(flows, list):
        reopen_matched_flow_ids = _reopen_flows(flows, directive_tokens)
        defs["flows"] = [_scope_flow(m, fl, flows, level, targeted_flow_ids, targeted_flow_aspects,
                                    targeted_req_ids, reopen_matched_flow_ids) for fl in flows]
    else:
        reopen_matched_flow_ids = set()
    if level >= 2 and isinstance(content, dict):
        _scope_requirement_tables(m, content, seg_obs, seg_sources, flows, targeted_flow_ids,
                                  targeted_req_ids, reopen_matched_flow_ids)
    return out


def _trim_graph_to_budget(m, graph: dict, max_bytes: int = 40_000) -> dict:
    """Deterministically trim graph nodes/edges to fit max_bytes while keeping boundaries/loops/digests."""
    if m._compact_bytes_len(graph) <= max_bytes:
        return graph
    orig_nodes = list(graph.get("nodes") or [])
    orig_edges = list(graph.get("edges") or [])
    boundaries = m.deepcopy(graph.get("boundaries", []))
    loops = m.deepcopy(graph.get("loops", []))
    extra = {k: m.deepcopy(v) for k, v in graph.items() if k not in ("nodes", "edges", "boundaries", "loops")}
    orig_sha = m.canonical_sha(graph)
    total = len(orig_nodes) + len(orig_edges)

    def _edge_endpoint(edge: object, side: str) -> object:
        if not isinstance(edge, dict):
            return None
        end = edge.get(side)
        return end.get("node_id") if isinstance(end, dict) else None

    def _build(mid: int) -> dict:
        if total <= 0:
            n_cnt, e_cnt = 0, 0
        else:
            n_cnt = min(len(orig_nodes), (len(orig_nodes) * mid) // total)
            e_cnt = min(len(orig_edges), mid - n_cnt)
        kept_nodes = orig_nodes[:n_cnt]
        kept_ids = {n.get("id") for n in kept_nodes if isinstance(n, dict)}
        kept_edges = [
            e
            for e in orig_edges[:e_cnt]
            if _edge_endpoint(e, "from") in kept_ids and _edge_endpoint(e, "to") in kept_ids
        ]
        return {
            **extra,
            "nodes": m.deepcopy(kept_nodes),
            "edges": m.deepcopy(kept_edges),
            "boundaries": boundaries,
            "loops": loops,
            "nodes_total": len(orig_nodes),
            "edges_total": len(orig_edges),
            "graph_sha256": orig_sha,
            "graph_trimmed": True,
            "edges_kept_valid": True,
        }

    lo, hi = 0, total
    best = _build(0)
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = _build(mid)
        if m._compact_bytes_len(cand) <= max_bytes:
            best = cand
            lo = mid + 1
        else:
            hi = mid - 1
    if m._compact_bytes_len(best) > max_bytes:
        raise ValueError("b_route_segmented_graph_trim_insufficient")
    return best
