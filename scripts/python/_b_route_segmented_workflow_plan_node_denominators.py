"""Segmented workflow plan node denominators."""

from __future__ import annotations


def _verify_segmented_plan_node_order(_owner, plan, manifest, labels, segments, material, global_ids, obligations):
    nodes, seen, stage = plan["nodes"], {}, -1
    _owner._require(type(nodes) is list and nodes, "nodes")
    coverage = {(phase, label): set() for phase in _owner.PHASES[:3] for label in labels}
    original_coverage = {(phase, label): set() for phase in ("generation", "independent-review") for label in labels}
    panels, panel_obligations, finals = [], set(), []
    for ordinal, node in enumerate(nodes):
        _owner._keys(node, "node_id phase ordinal candidate_labels segment_ids obligation_ids dependencies output_reserve final", "node")
        _owner._require(type(node["node_id"]) is str and _owner.re.fullmatch(r"[A-Za-z0-9_-]{1,64}", node["node_id"])
                 and node["node_id"] not in seen and type(node["ordinal"]) is int and node["ordinal"] == ordinal
                 and node["phase"] in _owner.PHASES and type(node["final"]) is bool, "node.identity_order")
        position = _owner.PHASES.index(node["phase"])
        _owner._require(position >= stage, "node.phase_order")
        stage = position
        for key in ("candidate_labels", "obligation_ids"):
            _owner._strings(node[key], "node." + key)
        for key in ("segment_ids", "dependencies"):
            _owner._strings(node[key], "node." + key, empty=True)
        _owner._require(set(node["dependencies"]) <= set(seen), "node.missing_out_of_order_parent")
        _owner._require(type(node["output_reserve"]) is int and 0 < node["output_reserve"] <= 26000, "node.output_reserve")
        _owner._require(set(node["segment_ids"]) <= set(segments), "node.segment_ids")
        _owner._require(set(node["obligation_ids"]) == _owner._closure(node["obligation_ids"], obligations), "node.dependency_closure")
        _owner._require(node["obligation_ids"] == [o for o in obligations if o in node["obligation_ids"]], "node.obligation_order")
        required = {s for oid in node["obligation_ids"] for s in obligations[oid]["segment_ids"]} - global_ids
        phase = node["phase"]
        if phase != "selection":
            _owner._require(len(node["candidate_labels"]) == 1 and node["candidate_labels"][0] in labels and not node["final"], "node.single_candidate")
            label = node["candidate_labels"][0]
            coverage[phase, label].update(node["obligation_ids"])
            if phase in {"generation", "independent-review"}:
                # This version uses the complete fixed obligation denominator.
                # It cannot demand foreign candidate citations while concealing
                # those original bytes from the turn performing the extraction.
                _owner._require(required <= set(node["segment_ids"]), "node.complete_original_closure")
                original_coverage[phase, label].update(node["segment_ids"])
            if phase != "generation":
                previous_phase = "generation" if phase == "synthesis" else "synthesis"
                parent_coverage = {o for parent in node["dependencies"] if seen[parent]["phase"] == previous_phase
                                   and seen[parent]["candidate_labels"] == [label] for o in seen[parent]["obligation_ids"]}
                _owner._require(set(node["obligation_ids"]) <= parent_coverage, "node.parent_coverage")
        else:
            _owner._require(node["candidate_labels"] == labels, "selection.fixed_equal_blind_candidates")
            if not node["final"]:
                _owner._require(required <= set(node["segment_ids"]), "selection.joint_original_closure")
                for label in labels:
                    reviewed = {o for p in node["dependencies"] if seen[p]["phase"] == "independent-review"
                                and seen[p]["candidate_labels"] == [label] for o in seen[p]["obligation_ids"]}
                    _owner._require(set(node["obligation_ids"]) <= reviewed, "selection.equal_review_denominator")
                panels.append(node["node_id"])
                panel_obligations.update(node["obligation_ids"])
            else:
                finals.append(node["node_id"])
                _owner._require(ordinal == len(nodes) - 1 and set(node["dependencies"]) == set(panels)
                         and set(node["obligation_ids"]) == set(obligations)
                         and node["segment_ids"] == manifest["final_required_segments"], "selection.final_complete_evidence")
        seen[node["node_id"]] = node
    _owner._require(len(finals) == 1 and panels and panel_obligations == set(obligations), "selection.full_global_denominator")
    for (phase, label), covered in coverage.items():
        _owner._require(covered == set(obligations), phase + ".omitted_obligations." + label)
    for (phase, label), covered in original_coverage.items():
        relevant = {sid for sid in segments if material[segments[sid]["material_id"]]["candidate_label"] in (None, label)} - global_ids
        _owner._require(relevant <= covered, phase + ".original_omission." + label)
    return nodes
