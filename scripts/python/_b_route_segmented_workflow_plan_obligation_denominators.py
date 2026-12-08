"""Segmented workflow plan obligation denominators."""

from __future__ import annotations


def _verify_plan_obligation_denominators(_owner, plan, manifest):
    segments = {s["segment_id"]: s for s in manifest["segments"]}
    material = {m["material_id"]: m for m in manifest["materials"]}
    global_ids = {s for s in segments if material[segments[s]["material_id"]]["role"] == "global"}
    obligations = {}
    _owner._require(type(plan["obligations"]) is list and plan["obligations"], "obligations")
    for row in plan["obligations"]:
        _owner._keys(row, "obligation_id kind segment_ids dependency_ids", "obligation")
        _owner._require(type(row["obligation_id"]) is str and row["obligation_id"] and row["obligation_id"] not in obligations
                 and row["kind"] in _owner.KINDS, "obligation.identity")
        _owner._strings(row["segment_ids"], "obligation.segment_ids")
        _owner._strings(row["dependency_ids"], "obligation.dependency_ids", empty=True)
        _owner._require(set(row["segment_ids"]) <= set(segments), "obligation.segments")
        obligations[row["obligation_id"]] = row
    expected_edges = sorted([[r["obligation_id"], d] for r in obligations.values() for d in r["dependency_ids"]])
    _owner._require(_owner._same(plan["dependency_edges"], expected_edges), "dependency.complete_denominator")
    for oid in obligations:
        _owner._closure([oid], obligations)
    _owner._require({sid for row in obligations.values() for sid in row["segment_ids"]} == set(segments), "obligation.full_original_denominator")
    return segments, material, global_ids, obligations
