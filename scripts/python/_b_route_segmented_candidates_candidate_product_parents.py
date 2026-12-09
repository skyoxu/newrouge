"""Segmented candidates candidate product parents."""

from __future__ import annotations


def _collect_candidate_paid_objects(_owner, core, plan, node, results, nodes, ancestors, label):
    phase = "generation" if node["phase"] in {"generation", "synthesis"} else "synthesis"
    if node["phase"] == "generation":
        values = {}
        for slot in plan["candidate_contract"]["slots"]:
            source = slot["generation_node"]
            if slot["candidate_label"] != label or source not in ancestors:
                continue
            core._require(source in results, "candidate_generation.actual_parent_missing")
            piece = next(p for p in _owner.verify_pieces(plan, nodes[source], results[source]["response"]["candidate_pieces"]) if p["slot_id"] == slot["slot_id"])
            values[slot["slot_id"]] = {"slot": slot, "piece": piece,
                "value": _owner.codec.strict_json_loads(piece["value_json"].encode("utf-8")),
                "result_digest": results[source]["result_digest"], "source_node": source, "synthesized": False}
    else:
        values = _owner._values(plan, results, label, phase)
        for row in values.values():
            row["source_node"] = row["slot"]["generation_node" if phase == "generation" else "synthesis_node"]
            row["synthesized"] = phase == "synthesis"
        if node["phase"] == "synthesis":
            for row in values.values():
                source = row["slot"]["synthesis_node"]
                if source in ancestors and source in results:
                    piece = next(p for p in _owner.verify_pieces(plan, nodes[source], results[source]["response"]["candidate_pieces"]) if p["slot_id"] == row["slot"]["slot_id"])
                    row.update(piece=piece, value=_owner.codec.strict_json_loads(piece["value_json"].encode("utf-8")),
                               result_digest=results[source]["result_digest"], source_node=source, synthesized=True)
    return phase, values
