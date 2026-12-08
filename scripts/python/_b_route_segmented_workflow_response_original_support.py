"""Segmented workflow response original support."""

from __future__ import annotations


def _verify_response_obligations_and_decisions(_owner, plan, response, oids, obligations, cited):
    covered = []
    for row in response["coverage"]:
        _owner._keys(row, "obligation_id citations", "coverage")
        _owner._require(row["obligation_id"] in oids, "coverage.unknown")
        evidence = cited(row["citations"])
        _owner._require(set(obligations[row["obligation_id"]]["segment_ids"]) <= evidence, "coverage.complete_original_sources")
        covered.append(row["obligation_id"])
    _owner._require(covered == oids, "coverage.missing_duplicate_order")
    expected_edges = [e for e in plan["dependency_edges"] if e[0] in oids]
    _owner._require(_owner._same(response["dependency_edges"], expected_edges), "response.new_missing_dependency")
    decision_ids, decided = [], set()
    for row in response["decisions"]:
        _owner._keys(row, "decision_id obligation_ids depends_on citations statement", "decision")
        _owner._require(type(row["decision_id"]) is str and row["decision_id"] and type(row["statement"]) is str and row["statement"].strip(), "decision.meaning")
        _owner._strings(row["obligation_ids"], "decision.obligations")
        _owner._strings(row["depends_on"], "decision.dependencies", empty=True)
        _owner._require(set(row["obligation_ids"]) <= set(oids)
                 and set(row["depends_on"]) == {d for oid in row["obligation_ids"] for d in obligations[oid]["dependency_ids"]}, "decision.complete_dependencies")
        _owner._require({s for oid in row["obligation_ids"] for s in obligations[oid]["segment_ids"]} <= cited(row["citations"]), "decision.support")
        decision_ids.append(row["decision_id"])
        decided.update(row["obligation_ids"])
    _owner._require(len(decision_ids) == len(set(decision_ids)) and decided == set(oids), "decision.omission_duplicate")
    return expected_edges
