"""Segmented candidates candidate completion."""

from __future__ import annotations


def verify_product_checks(_owner, plan, node, response, products):
    core = _owner._core()
    expected = [(p["candidate_label"], s["slot_id"], s["raw_digest"]) for p in products for s in p["slots"]]
    if node["phase"] not in {"independent-review", "selection"}:
        expected = []
    checks = response["product_checks"]
    core._require(type(checks) is list and len(checks) == len(expected), "product_review.complete_denominator")
    actual = []
    for check in checks:
        core._keys(check, "candidate_label slot_id raw_digest verdict citations", "product_check")
        core._require(check["verdict"] == "supported" and type(check["citations"]) is list and check["citations"], "product_review.not_supported")
        actual.append((check["candidate_label"], check["slot_id"], check["raw_digest"]))
    core._require(actual == expected, "product_review.mixed_stale_duplicate_order")
    return _owner.deepcopy(checks)


def verify_joint_checks(_owner, plan, node, response, products):
    core = _owner._core()
    checks = response["joint_checks"]
    core._require(type(checks) is list, "joint_review.checks_list")
    expected = []
    if node["phase"] in {"independent-review", "selection"}:
        material = {m["material_id"]: m for m in plan["manifest"]["materials"]}
        globals_ = {s["segment_id"] for s in plan["manifest"]["segments"] if material[s["material_id"]]["role"] == "global"}
        for product in products:
            provided = {s["slot_id"]: s["raw_digest"] for s in product["slots"]}
            for domain in product["object_domain"]["interaction_domains"]:
                if not set(domain["member_slot_ids"]) & set(provided):
                    continue
                core._require(set(domain["member_slot_ids"]) <= set(provided)
                              and all(provided[d["slot_id"]] == d["raw_digest"] for d in domain["member_digests"])
                              and set(domain["required_original_segments"]) <= set(node["segment_ids"]) | globals_
                              and set(domain["source_obligation_ids"]) <= set(node["obligation_ids"]),
                              "joint_review.complete_body_and_originals_required")
                expected.append({k: _owner.deepcopy(domain[k]) for k in ("candidate_label", "domain_digest", "member_digests", "interaction_edges", "source_obligation_ids")})
    core._require(len(checks) == len(expected), "joint_review.complete_domain_denominator")
    for actual, domain in zip(checks, expected):
        core._keys(actual, "candidate_label domain_digest member_digests interaction_edges source_obligation_ids verdict citations", "joint_review")
        core._require(core._same({k: actual[k] for k in domain}, domain)
                      and actual["verdict"] == "supported" and type(actual["citations"]) is list and actual["citations"],
                      "joint_review.mixed_stale_partial_or_unsupported")
    return _owner.deepcopy(checks)


def verify_piece_parents(_owner, plan, node, response, products):
    core = _owner._core()
    if node["phase"] not in {"generation", "synthesis"} or plan["candidate_contract"] is None:
        return
    actual = [{"slot_id": s["slot_id"], "raw_digest": s["raw_digest"]} for p in products for s in p["slots"]]
    sources = {s["slot_id"]: s["value_json"] for p in products for s in p["slots"]}
    for piece in response["candidate_pieces"]:
        core._require(core._same(piece["parent_piece_refs"], actual), "candidate_piece.complete_actual_generation_parents")
        if node["phase"] == "synthesis":
            core._require(piece["slot_id"] in sources, "candidate_piece.missing_original_generation")
            core._require(piece["value_json"] == sources[piece["slot_id"]] or piece["change_reason"].strip(), "candidate_piece.unexplained_revision")


def completion_proof(_owner, root, run_dir, plan, prefix):
    core = _owner._core()
    if plan["candidate_contract"] is None:
        return None
    results = core.verify_completed_prefix(root, plan, prefix)
    final = plan["nodes"][-1]
    products = _owner.materials_for_node(root, run_dir, plan, final, prefix)
    selected = results[final["node_id"]]["response"]["selected_label"]
    value = {"schema_version": _owner.PROOF, "protocol": core.PROTOCOL, "plan_digest": plan["plan_digest"],
             "products": [{**{k: _owner.deepcopy(v) for k, v in p.items() if k != "slots"},
                           "original_candidate_id": next(c["candidate_id"] for c in plan["manifest"]["candidates"] if c["label"] == p["candidate_label"])} for p in products],
             "selected_original_candidate": next(c["candidate_id"] for c in plan["manifest"]["candidates"] if c["label"] == selected),
             "paid_results": [{"node_id": n["node_id"], "result_digest": results[n["node_id"]]["result_digest"]} for n in plan["nodes"]],
             "new_segmented_candidate_qualified": True, "legacy_native_admission": False,
             "configured_reasoning_effort": "high", "provider_actual_reasoning": "unknown",
             "physical_model_identity": "unknown", "provider_model_identity": "unknown",
             "formal_adoption": False, "readiness": False, "b_default_active": False}
    value["proof_digest"] = _owner.codec.canonical_digest(value)
    return value


def verify_proof(_owner, root, *, run_dir, plan, proof):
    """Fresh own-protocol verification, outside any consumer locks.

    The journal's read-only mode cannot repair counters or continue publication.
    All paid protocols are replayed once in that original-owner snapshot, then
    genuine in-memory tokens are reused for local closure and host checks.
    """
    import _b_route_segmented_runtime as runtime
    import _b_route_segmented_journal as journal
    core = _owner._core()
    core._require(plan["candidate_contract"] is not None and type(proof) is dict, "candidate_proof.production_required")
    with runtime.verified_run(root, run_dir, plan):
        with journal.open_workflow(root, run_dir=run_dir, plan=plan, read_only=True) as session:
            snapshot = session.snapshot()
            core._require(snapshot["blocked"] is None and len(snapshot["completed"]) == len(plan["nodes"]), "candidate_proof.incomplete_or_unknown")
            results = {}
            for node, item in zip(plan["nodes"], snapshot["completed"]):
                core._require(item["node_id"] == node["node_id"], "candidate_proof.prefix_order")
                token = item.get("verified_result")
                if type(token) is not core.VerifiedResult:
                    token = core.replay_verified_result(root, plan, node, item["reservation"], item["result"])
                core.validate_verified_result(plan, node, item["reservation"], token)
                core._fresh_turn(root, run_dir, plan, results, token["binding"])
                results[node["node_id"]] = token
            actual = _owner.completion_proof(root, run_dir, plan, core.capture_completed_prefix(root, plan, results))
            core._require(core._same(actual, proof), "candidate_proof.original_evidence_mismatch")
            return actual
