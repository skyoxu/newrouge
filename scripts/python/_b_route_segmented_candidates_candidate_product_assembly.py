"""Segmented candidates candidate product assembly."""

from __future__ import annotations

import _b_route_segmented_candidates_candidate_product_parents as _candidate_product_parents


def _assemble_candidate_owned_product(_owner, core, plan, node, results, nodes, ancestors, label, context, products):
    phase, values = _candidate_product_parents._collect_candidate_paid_objects(_owner, core, plan, node, results, nodes, ancestors, label)
    if node["final"]:
        seeds = [s for s in plan["candidate_contract"]["final_required_slot_ids"] if s in values]
    elif node["phase"] == "generation":
        seeds = {dependency for slot in _owner.expected_slots(plan, node) for dependency in slot["dependency_slot_ids"] if dependency in values}
    else:
        seeds = [sid for sid, row in values.items() if set(row["slot"]["obligation_ids"]) & set(node["obligation_ids"])]
    domains = _owner.derive_review_domains(plan, values, context=context) if phase == "synthesis" else []
    selected = _owner.review_interaction_closure(values, seeds, domains) if domains else _owner._closed_slots(values, seeds)
    core._require(all(values[s]["source_node"] in ancestors for s in selected), "candidate_closure.undeclared_paid_parent")
    if not node["final"]:
        core._require(all(set(values[s]["slot"]["obligation_ids"]) <= set(node["obligation_ids"]) for s in selected), "candidate_closure.missing_original_source_obligations")
    if phase == "generation":
        domain, digest, reviews = {"stage": "unassembled_generation_objects"}, None, []
    else:
        content = _owner._content(values)
        domain = _owner._business_check(content, context)
        domain["slot_edges"] = [[sid, target] for sid, targets in _owner._edges(values).items() for target in sorted(targets)]
        domain["all_slot_digests"] = {sid: core._raw(row["piece"]["value_json"].encode("utf-8")) for sid, row in values.items()}
        domain["global_ids_are_metadata_not_unseen_bodies"] = True
        domain["provided_slot_ids"] = selected
        domain["interaction_domains"] = domains
        digest = _owner.codec.canonical_digest({"schema_version": _owner.PRODUCT, "protocol": core.PROTOCOL,
            "plan_digest": plan["plan_digest"], "candidate_label": label, "content": content,
            "synthesis_results": [row["result_digest"] for row in values.values()]})
        reviews = _owner._reviewed(plan, results, label, values, domains) if node["phase"] == "selection" else []
        global_ids = {s["segment_id"] for s in plan["manifest"]["segments"]
                      if next(m for m in plan["manifest"]["materials"] if m["material_id"] == s["material_id"])["role"] == "global"}
        for joint in domains:
            if set(joint["member_slot_ids"]) & set(selected):
                core._require(set(joint["member_slot_ids"]) <= set(selected)
                              and set(joint["required_original_segments"]) <= set(node["segment_ids"]) | global_ids
                              and set(joint["source_obligation_ids"]) <= set(node["obligation_ids"]),
                              "candidate.joint_review_body_or_original_closure_missing")
    slots = []
    for sid in selected:
        row = values[sid]
        generation = results[row["slot"]["generation_node"]]["result_digest"]
        original_piece = next(p for p in results[row["slot"]["generation_node"]]["response"]["candidate_pieces"] if p["slot_id"] == sid)
        original_json = original_piece["value_json"]
        slots.append({"slot_id": sid, "target": row["slot"]["target"], "value_json": row["piece"]["value_json"],
                      "raw_digest": core._raw(row["piece"]["value_json"].encode("utf-8")),
                      "generation_value_json": original_json if row["synthesized"] and original_json != row["piece"]["value_json"] else None,
                      "generation_raw_digest": core._raw(original_json.encode("utf-8")),
                      "generation_result_digest": generation,
                      "synthesis_result_digest": row["result_digest"] if row["synthesized"] else None})
    products.append({"candidate_label": label,
                     # Only a plan-bound blinded identity enters any model
                     # request. Original native IDs remain in the host map.
                     "candidate_id": _owner.codec.canonical_digest({"plan_digest": plan["plan_digest"], "blind_label": label}),
                     "stage": ("generation-fragments" if node["phase"] == "generation" else "synthesis-inputs") if phase == "generation" else "assembled-original",
                     "content_digest": digest, "slots": slots, "object_domain": domain, "review_result_digests": reviews})
