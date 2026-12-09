"""Segmented workflow response candidate support."""

from __future__ import annotations


def _verify_response_candidate_proofs(_owner, plan, node, response, obligations, candidate_products, candidate_contract, cited):
    import _b_route_segmented_candidates as products
    products.verify_pieces(plan, node, response["candidate_pieces"])
    if plan["candidate_contract"] is not None:
        _owner._require(type(candidate_contract) is dict and "source_frame" in candidate_contract, "candidate.current_source_contract_required")
        products.verify_piece_source_scope(plan, node, response["candidate_pieces"], candidate_contract["source_frame"])
        if node["phase"] == "independent-review":
            original_pieces = [{"value_json": slot["value_json"]} for product in candidate_products for slot in product["slots"]]
            original_pieces.extend({"value_json": slot["generation_value_json"]} for product in candidate_products for slot in product["slots"] if slot["generation_value_json"] is not None)
            products.verify_piece_source_scope(plan, node, original_pieces, candidate_contract["source_frame"])
    for piece in response["candidate_pieces"]:
        supplied = cited(piece["citations"])
        slot = next(s for s in plan["candidate_contract"]["slots"] if s["slot_id"] == piece["slot_id"])
        _owner._require({s for oid in slot["obligation_ids"] for s in obligations[oid]["segment_ids"]} <= supplied, "candidate_piece.complete_source_basis")
    products.verify_product_checks(plan, node, response, list(candidate_products))
    products.verify_joint_checks(plan, node, response, list(candidate_products))
    products.verify_piece_parents(plan, node, response, list(candidate_products))
    for check in response["product_checks"]:
        cited(check["citations"])
    for check in response["joint_checks"]:
        evidence = cited(check["citations"])
        actual_domains = [d for p in candidate_products for d in p["object_domain"]["interaction_domains"]
                          if d["domain_digest"] == check["domain_digest"]]
        _owner._require(len(actual_domains) == 1 and set(actual_domains[0]["required_original_segments"]) <= evidence,
                 "joint_review.complete_source_citations")
