"""Segmented workflow response checks."""

from __future__ import annotations

import _b_route_segmented_workflow_response_candidate_support as _response_candidate_support
import _b_route_segmented_workflow_response_original_support as _response_original_support
import _b_route_segmented_workflow_response_phase_support as _response_phase_support


def verify_response(_owner, plan, node, response, *, candidate_products, candidate_contract):
    """Host structural/source closure; independent semantic proof is separate."""
    _owner._keys(response, "schema_version protocol run_id plan_digest node_id phase coverage decisions dependency_edges unresolved findings checks comparisons candidate_pieces product_checks joint_checks selected_label rationale derived_not_lossless", "response")
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise _owner.DependencyUnavailable("segmented_response_schema_backend_unavailable") from exc
    schema_envelope = {"protocol": _owner.PROTOCOL, "run_id": plan["run_id"], "plan_digest": plan["plan_digest"],
                       "node_id": node["node_id"], "phase": node["phase"]}
    _owner._require(next(Draft202012Validator(_owner._logical_output_schema(schema_envelope)).iter_errors(response), None) is None,
             "response.complete_output_schema")
    _owner._require(response["schema_version"] == _owner.RESPONSE and response["protocol"] == _owner.PROTOCOL
             and response["run_id"] == plan["run_id"] and response["plan_digest"] == plan["plan_digest"]
             and response["node_id"] == node["node_id"] and response["phase"] == node["phase"]
             and response["derived_not_lossless"] is True, "response.mixed_identity")
    segments = {s["segment_id"]: s for s in plan["manifest"]["segments"]}
    obligations = {o["obligation_id"]: o for o in plan["obligations"]}
    oids = node["obligation_ids"]
    by_node = {n["node_id"]: n for n in plan["nodes"]}
    by_material = {m["material_id"]: m for m in plan["manifest"]["materials"]}
    allowed = set(node["segment_ids"]) | {s for s in segments if by_material[segments[s]["material_id"]]["role"] == "global"}
    pending, visited = list(node["dependencies"]), set()
    while pending:
        parent = pending.pop()
        if parent not in visited:
            visited.add(parent)
            allowed.update(by_node[parent]["segment_ids"])
            pending.extend(by_node[parent]["dependencies"])

    def cited(rows):
        _owner._require(type(rows) is list and rows, "citation.missing")
        seen = set()
        for citation in rows:
            _owner._keys(citation, "segment_id start end raw_digest", "citation")
            sid = citation["segment_id"]
            _owner._require(type(sid) is str and sid in segments and sid in allowed and sid not in seen, "citation.unknown_duplicate_or_unseen")
            original = segments[sid]
            _owner._require(type(citation["start"]) is int and type(citation["end"]) is int
                     and _owner._same(citation, {k: original[k] for k in citation}), "citation.exact_original_segment")
            seen.add(sid)
        return seen

    for key in ("coverage", "decisions", "unresolved", "findings", "checks", "comparisons", "dependency_edges"):
        _owner._require(type(response[key]) is list, "response." + key)
    expected_edges = _response_original_support._verify_response_obligations_and_decisions(_owner, plan, response, oids, obligations, cited)
    _response_phase_support._verify_response_phase_denominators(_owner, plan, node, response, oids, obligations, expected_edges, cited)
    _response_candidate_support._verify_response_candidate_proofs(_owner,
        plan, node, response, obligations, candidate_products, candidate_contract, cited,
    )
    return _owner.deepcopy(response)
