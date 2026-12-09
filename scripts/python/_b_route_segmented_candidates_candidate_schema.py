"""Segmented candidates candidate schema."""

from __future__ import annotations


def _core(_owner):
    import _b_route_segmented_workflow as core
    return core


def validate_contract(_owner, plan):
    core = _owner._core()
    contract = plan["candidate_contract"]
    if contract is None:
        return None
    core._keys(contract, "schema_version source_input_identity slots final_required_slot_ids", "candidate_contract")
    core._require(contract["schema_version"] == _owner.CONTRACT and type(contract["source_input_identity"]) is str
                  and contract["source_input_identity"].startswith("sha256:"), "candidate_contract.identity")
    core._require(type(contract["slots"]) is list and contract["slots"], "candidate_contract.slots")
    nodes = {n["node_id"]: n for n in plan["nodes"]}
    labels = [c["label"] for c in plan["manifest"]["candidates"]]
    slots = {}
    for row in contract["slots"]:
        core._keys(row, "slot_id candidate_label target generation_node synthesis_node obligation_ids dependency_slot_ids", "candidate_slot")
        sid = row["slot_id"]
        core._require(type(sid) is str and sid and sid not in slots and row["candidate_label"] in labels
                      and row["target"] in _owner.TARGETS, "candidate_slot.identity")
        core._strings(row["obligation_ids"], "candidate_slot.obligations")
        core._strings(row["dependency_slot_ids"], "candidate_slot.dependencies", empty=True)
        for phase, key in (("generation", "generation_node"), ("synthesis", "synthesis_node")):
            core._require(row[key] in nodes and nodes[row[key]]["phase"] == phase
                          and nodes[row[key]]["candidate_labels"] == [row["candidate_label"]]
                          and set(row["obligation_ids"]) <= set(nodes[row[key]]["obligation_ids"]), "candidate_slot.actual_phase")
        core._require(row["generation_node"] in nodes[row["synthesis_node"]]["dependencies"], "candidate_slot.original_parent")
        slots[sid] = row
    for row in slots.values():
        core._require(all(s in slots and slots[s]["candidate_label"] == row["candidate_label"] for s in row["dependency_slot_ids"]), "candidate_slot.dependency_identity")
        core._require(all(nodes[slots[s]["generation_node"]]["ordinal"] <= nodes[row["generation_node"]]["ordinal"]
                          for s in row["dependency_slot_ids"]), "candidate_slot.future_generation_dependency")
    for node in plan["nodes"]:
        if node["phase"] == "selection":
            continue
        core._require(len(node["candidate_labels"]) == 1, "candidate_view.single_identity")
        for parent in node["dependencies"]:
            core._require(nodes[parent]["candidate_labels"] == node["candidate_labels"], "candidate_view.foreign_private_parent")
    for label in labels:
        rows = [s for s in slots.values() if s["candidate_label"] == label]
        core._require({s["target"] for s in rows} == set(_owner.TARGETS)
                      and sum(s["target"] == "source_identity" for s in rows) == 1, "candidate_slot.complete_business_shape")
    core._strings(contract["final_required_slot_ids"], "candidate_contract.final_closure", empty=True)
    core._require(set(contract["final_required_slot_ids"]) <= set(slots), "candidate_contract.final_unknown_slot")
    core._require(all(not c["material_ids"] for c in plan["manifest"]["candidates"]), "candidate_contract.no_preexisting_candidate_substitution")
    return _owner.deepcopy(contract)


def expected_slots(_owner, plan, node):
    contract = plan["candidate_contract"]
    if contract is None or node["phase"] not in {"generation", "synthesis"}:
        return []
    key = "generation_node" if node["phase"] == "generation" else "synthesis_node"
    return [row for row in contract["slots"] if row[key] == node["node_id"]]


def _target_schema(_owner, target):
    validator = _owner.schemas.validator(_owner.candidate.SCHEMA, auxiliary=True)
    content = validator.schema["properties"]["content"]
    schema = content
    for key in target.split("."):
        schema = schema["properties"][key]
    return validator.evolve(schema=schema)


def verify_pieces(_owner, plan, node, pieces):
    core = _owner._core()
    core._require(type(pieces) is list, "candidate_pieces.list")
    expected = _owner.expected_slots(plan, node)
    core._require([p.get("slot_id") for p in pieces if type(p) is dict] == [s["slot_id"] for s in expected]
                  and len(pieces) == len(expected), "candidate_pieces.complete_ordered_slots")
    for piece, slot in zip(pieces, expected):
        core._keys(piece, "slot_id value_json citations parent_piece_refs change_reason", "candidate_piece")
        core._require(type(piece["value_json"]) is str and piece["value_json"].strip(), "candidate_piece.actual_json")
        value = _owner.codec.strict_json_loads(piece["value_json"].encode("utf-8"))
        error = next(_owner._target_schema(slot["target"]).iter_errors(value), None)
        core._require(error is None, "candidate_piece.original_business_schema." + slot["target"])
        core._require(type(piece["citations"]) is list and piece["citations"], "candidate_piece.source_citations")
        core._require(type(piece["parent_piece_refs"]) is list and type(piece["change_reason"]) is str, "candidate_piece.parent_shape")
        for parent in piece["parent_piece_refs"]:
            core._keys(parent, "slot_id raw_digest", "candidate_piece.parent_ref")
        if node["phase"] == "generation":
            core._require(piece["change_reason"] == "", "candidate_piece.not_invented_generation_revision")
    return _owner.deepcopy(pieces)


def _values(_owner, plan, results, label, phase):
    """Only called after the common engine verifies its opaque prefix."""
    core = _owner._core()
    nodes = {n["node_id"]: n for n in plan["nodes"]}
    key = "generation_node" if phase == "generation" else "synthesis_node"
    values = {}
    for slot in plan["candidate_contract"]["slots"]:
        if slot["candidate_label"] != label:
            continue
        node_id = slot[key]
        core._require(node_id in results, "candidate_piece.missing_completed_parent")
        response = results[node_id]["response"]
        verified = _owner.verify_pieces(plan, nodes[node_id], response["candidate_pieces"])
        piece = next(p for p in verified if p["slot_id"] == slot["slot_id"])
        values[slot["slot_id"]] = {"slot": slot, "piece": piece,
            "value": _owner.codec.strict_json_loads(piece["value_json"].encode("utf-8")),
            "result_digest": results[node_id]["result_digest"]}
    return values
