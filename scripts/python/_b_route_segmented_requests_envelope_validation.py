"""Segmented requests envelope validation."""

from __future__ import annotations

import _b_route_segmented_requests_envelope_originals as _envelope_originals


def _envelope(_owner, value, reserve):
    _owner._closed(value, _owner._ENVELOPE_FIELDS, "envelope_fields")
    if value["schema_version"] != _owner.ENVELOPE or value["protocol"] != _owner.PROTOCOL:
        _owner._fail("protocol")
    if value["phase"] not in ("generation", "synthesis", "independent-review", "selection"):
        _owner._fail("phase")
    if type(value["final"]) is not bool or value["final"] and value["phase"] != "selection":
        _owner._fail("final_phase")
    for name in ("run_id", "node_id"):
        _owner._text(value[name], name)
    for name in ("plan_digest", "manifest_digest"):
        _owner._digest(value[name], name)
    if type(value["ordinal"]) is not int or value["ordinal"] < 0:
        _owner._fail("ordinal")
    if type(reserve) is not int or not 1 <= reserve <= _owner.CONTEXT_TOKEN_LIMIT:
        _owner._fail("output_reserve")
    if type(value["output_reserve"]) is not int or value["output_reserve"] != reserve:
        _owner._fail("output_reserve_binding")
    _owner._strings(value["candidate_labels"], "candidate_labels")
    _owner._strings(value["dimensions"], "dimensions")
    _owner._candidate_products(value)
    for name in ("segment_refs", "citation_catalog", "original_segments", "global_constraints", "predecessors", "obligations", "dependency_edges"):
        if type(value[name]) is not list:
            _owner._fail(name)
    _envelope_originals._verify_envelope_original_segments(_owner, value)
    prior = set()
    for row in value["predecessors"]:
        _owner._closed(row, {"node_id", "result_digest", "output"}, "predecessor_fields")
        ident = _owner._text(row["node_id"], "predecessor_id")
        if ident in prior or type(row["output"]) is not dict:
            _owner._fail("predecessor_duplicate_or_output")
        prior.add(ident)
        _owner._digest(row["result_digest"], "predecessor_digest")
    obligations = set()
    for row in value["obligations"]:
        _owner._closed(row, {"obligation_id", "segment_ids", "dependency_ids", "kind"}, "obligation_fields")
        ident = _owner._text(row["obligation_id"], "obligation_id")
        if ident in obligations:
            _owner._fail("duplicate_obligation")
        obligations.add(ident)
        _owner._strings(row["segment_ids"], "obligation_segments", empty=True)
        _owner._strings(row["dependency_ids"], "obligation_dependencies", empty=True)
        _owner._text(row["kind"], "obligation_kind")
    edges = set()
    for edge in value["dependency_edges"]:
        if type(edge) is not list or len(edge) != 2:
            _owner._fail("dependency_edge")
        for item in edge:
            _owner._text(item, "dependency_endpoint")
        if tuple(edge) in edges:
            _owner._fail("duplicate_dependency_edge")
        edges.add(tuple(edge))
    _owner._json_text(value)
