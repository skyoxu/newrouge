"""Segmented workflow phase envelope."""

from __future__ import annotations


def _envelope(_owner, root, plan, node, results, *, run_dir):
    manifest = plan["manifest"]
    by_material = {m["material_id"]: m for m in manifest["materials"]}
    segments = {s["segment_id"]: s for s in manifest["segments"]}
    originals = []
    for sid in node["segment_ids"]:
        part = segments[sid]
        raw = _owner._read(root, by_material[part["material_id"]]["path"])[part["start"]:part["end"]]
        _owner._require(_owner._raw(raw) == part["raw_digest"], "envelope.original_changed")
        originals.append({"segment_id": sid, "text": raw.decode("utf-8", errors="strict")})
    globals_ = [{"material_id": m["material_id"], "raw_digest": m["raw_digest"],
                 "text": _owner._read(root, m["path"]).decode("utf-8", errors="strict")}
                for m in manifest["materials"] if m["role"] == "global"]
    predecessors = []
    for parent in node["dependencies"]:
        response = results[parent]["response"]
        if plan["candidate_contract"] is None:
            derived = _owner.deepcopy(response)
        else:
            # Explicit derived records, not a truncated original draft posing
            # as lossless evidence. Complete needed objects travel separately.
            derived = {"schema_version": "newrouge.b-route-segmented-derived-decisions.v1",
                       "original_response_digest": _owner.codec.canonical_digest(response), "derived_not_lossless": True,
                       "candidate_piece_refs": [{"slot_id": p["slot_id"], "raw_digest": _owner._raw(p["value_json"].encode("utf-8")),
                                                 "parent_piece_refs": _owner.deepcopy(p["parent_piece_refs"]), "change_reason": p["change_reason"]} for p in response["candidate_pieces"]],
                       "records": {k: _owner.deepcopy(response[k]) for k in ("coverage", "decisions", "dependency_edges", "unresolved", "findings", "checks", "comparisons", "product_checks", "joint_checks")}}
        predecessors.append({"node_id": parent, "result_digest": results[parent]["result_digest"], "output": derived})
    products = []
    if plan["candidate_contract"] is not None:
        _owner._require(run_dir is not None, "candidate.actual_run_required")
        import _b_route_segmented_candidates as candidate_products
        products = candidate_products.materials_for_node(root, run_dir, plan, node, _owner._capture_prefix(root, plan, results))
    local_contract = _owner.deepcopy(plan["candidate_contract"])
    if local_contract is not None:
        local_contract = candidate_products.request_contract(root, run_dir, plan, node)
    return {"schema_version": _owner.ENVELOPE, "protocol": _owner.PROTOCOL, "run_id": plan["run_id"], "plan_digest": plan["plan_digest"],
            "manifest_digest": manifest["manifest_digest"], "node_id": node["node_id"], "phase": node["phase"],
            "ordinal": node["ordinal"], "candidate_labels": _owner.deepcopy(node["candidate_labels"]),
            "dimensions": _owner.deepcopy(plan["dimensions"]), "segment_refs": [_owner.deepcopy(segments[s]) for s in node["segment_ids"]],
            "citation_catalog": _owner.deepcopy(manifest["segments"]),
            "candidate_contract": local_contract, "candidate_products": products,
            "global_constraints": globals_, "original_segments": originals, "predecessors": predecessors,
            "obligations": [_owner.deepcopy(o) for o in plan["obligations"] if o["obligation_id"] in node["obligation_ids"]],
            "dependency_edges": [_owner.deepcopy(e) for e in plan["dependency_edges"] if e[0] in node["obligation_ids"]],
            "output_reserve": node["output_reserve"], "final": node["final"]}
