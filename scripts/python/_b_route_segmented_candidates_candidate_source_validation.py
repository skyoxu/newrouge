"""Segmented candidates candidate source validation."""

from __future__ import annotations


def verify_piece_source_scope(_owner, plan, node, pieces, source_frame):
    """A slot label cannot conceal a body's actual declared source uses.

    Without a qualified finer byte-region mapping, the referenced original file
    is the conservative closure. Existing external Requirement namespaces cannot
    be guessed from a matching unqualified block ID; they retain the full source
    denominator until the qualified original owner supplies a narrower mapping.
    """
    if plan["candidate_contract"] is None or node["phase"] not in {"generation", "independent-review"}:
        return
    core = _owner._core()
    core._require(type(source_frame) is dict and type(source_frame.get("source_block_paths")) is dict, "candidate.actual_source_frame")
    paths = source_frame["source_block_paths"]
    proposals = source_frame["audited_requirements"]["proposals"]
    requirements = {r["proposal_id"]: r["source_block_ids"] for r in proposals}
    required_paths, external = set(), False
    for piece in pieces:
        value = _owner.codec.strict_json_loads(piece["value_json"].encode("utf-8"))
        for obj in _owner.candidate.walk(value):
            block_ids = obj.get("source_block_ids", [])
            if type(block_ids) is list:
                for block_id in block_ids:
                    if block_id in paths:
                        required_paths.add(paths[block_id])
                    else:
                        external = True
            rids = obj.get("requirement_ids", [])
            if type(obj.get("requirement_id")) is str:
                rids = [*rids, obj["requirement_id"]] if type(rids) is list else [obj["requirement_id"]]
            if type(rids) is list:
                for rid in rids:
                    if rid in requirements:
                        required_paths.update(paths[b] for b in requirements[rid] if b in paths)
                    else:
                        external = True
    manifest = plan["manifest"]
    materials = {m["material_id"]: m for m in manifest["materials"]}
    if external:
        required = {s["segment_id"] for s in manifest["segments"]}
    else:
        core._require(required_paths <= {m["path"] for m in manifest["materials"]}, "candidate.actual_source_original_missing_from_inventory")
        required = {s["segment_id"] for s in manifest["segments"] if materials[s["material_id"]]["path"] in required_paths}
    globals_ = {s["segment_id"] for s in manifest["segments"] if materials[s["material_id"]]["role"] == "global"}
    core._require(required <= set(node["segment_ids"]) | globals_, "candidate.actual_source_closure_not_in_current_request")


def _reviewed(_owner, plan, results, label, values, domains):
    checked, reviewed_domains, identities = set(), set(), []
    for node in plan["nodes"]:
        if node["phase"] != "independent-review" or node["candidate_labels"] != [label] or node["node_id"] not in results:
            continue
        response = results[node["node_id"]]["response"]
        for row in response["product_checks"]:
            sid = row["slot_id"]
            if row["candidate_label"] == label and sid in values:
                _owner._core()._require(row["raw_digest"] == _owner._core()._raw(values[sid]["piece"]["value_json"].encode("utf-8"))
                                 and row["verdict"] == "supported", "candidate.review_exact_original")
                checked.add(sid)
        original_products = results[node["node_id"]]["candidate_products"]
        verified_joint = _owner.verify_joint_checks(plan, node, response, original_products)
        for row in verified_joint:
            if row["candidate_label"] == label:
                reviewed_domains.add(row["domain_digest"])
        identities.append(results[node["node_id"]]["result_digest"])
    _owner._core()._require(checked == set(values), "candidate.semantic_review_omission")
    _owner._core()._require(reviewed_domains == {d["domain_digest"] for d in domains}, "candidate.joint_semantic_review_omission")
    return identities
