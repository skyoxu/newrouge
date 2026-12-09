"""Segmented workflow response phase support."""

from __future__ import annotations


def _verify_response_phase_denominators(_owner, plan, node, response, oids, obligations, expected_edges, cited):
    for key in ("unresolved", "findings"):
        for row in response[key]:
            _owner._keys(row, "obligation_id reason citations", key)
            _owner._require(row["obligation_id"] in oids and type(row["reason"]) is str and row["reason"].strip(), key + ".shape")
            cited(row["citations"])
    if node["phase"] == "independent-review":
        checked = []
        for row in response["checks"]:
            _owner._keys(row, "obligation_id verdict citations", "check")
            _owner._require(row["obligation_id"] in oids and row["verdict"] == "supported", "review.not_supported")
            _owner._require(set(obligations[row["obligation_id"]]["segment_ids"]) <= cited(row["citations"]), "review.complete_originals")
            checked.append(row["obligation_id"])
        _owner._require(checked == oids, "review.complete_denominator")
    else:
        _owner._require(response["checks"] == [], "response.wrong_phase_checks")
    if node["phase"] == "selection":
        cells = []
        for row in response["comparisons"]:
            _owner._keys(row, "candidate_label dimension obligation_ids assessment citations cross_impacts", "comparison")
            _owner._require(row["candidate_label"] in node["candidate_labels"] and row["dimension"] in plan["dimensions"]
                     and _owner._same(row["obligation_ids"], oids) and type(row["assessment"]) is str and row["assessment"].strip(), "comparison.equal_denominator")
            _owner._require({s for oid in oids for s in obligations[oid]["segment_ids"]} <= cited(row["citations"]), "comparison.complete_equal_original_basis")
            _owner._require(type(row["cross_impacts"]) is list, "comparison.cross_impacts")
            impacts = []
            for impact in row["cross_impacts"]:
                _owner._keys(impact, "from to explanation citations", "impact")
                _owner._require(impact["from"] in oids and impact["to"] in oids and type(impact["explanation"]) is str and impact["explanation"].strip(), "impact.closure")
                cited(impact["citations"])
                impacts.append([impact["from"], impact["to"]])
            _owner._require(_owner._same(impacts, expected_edges), "comparison.complete_interaction_denominator")
            cells.append((row["candidate_label"], row["dimension"]))
        _owner._require(cells == [(c, d) for c in node["candidate_labels"] for d in plan["dimensions"]], "comparison.missing_duplicate_order")
    else:
        _owner._require(response["comparisons"] == [], "response.wrong_phase_comparisons")
    _owner._require(type(response["rationale"]) is str, "response.rationale")
    if node["final"]:
        _owner._require(response["selected_label"] in node["candidate_labels"] and response["rationale"].strip(), "selection.original_candidate_only")
    else:
        _owner._require(response["selected_label"] is None, "selection.premature_choice")
    _owner._require(not response["unresolved"] and not response["findings"], "response.unresolved_or_conflict")
