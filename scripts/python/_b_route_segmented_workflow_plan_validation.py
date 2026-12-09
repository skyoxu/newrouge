"""Segmented workflow plan validation."""

from __future__ import annotations

import _b_route_segmented_workflow_plan_node_denominators as _plan_node_denominators
import _b_route_segmented_workflow_plan_obligation_denominators as _plan_obligation_denominators


def _closure(_owner, ids, obligations):
    result, pending = set(ids), list(ids)
    while pending:
        current = pending.pop()
        _owner._require(current in obligations, "obligation.unknown")
        for dependency in obligations[current]["dependency_ids"]:
            if dependency not in result:
                result.add(dependency)
                pending.append(dependency)
    return result


def build_plan(_owner, manifest, *, planner, dimensions, obligations, dependency_edges, nodes, candidate_contract):
    value = {"schema_version": _owner.PLAN, "protocol": _owner.PROTOCOL, "run_id": manifest["run_id"],
             "planner": planner, "manifest": _owner.deepcopy(manifest), "dimensions": _owner.deepcopy(dimensions),
             "obligations": _owner.deepcopy(obligations), "dependency_edges": _owner.deepcopy(dependency_edges), "nodes": _owner.deepcopy(nodes),
             "candidate_contract": _owner.deepcopy(candidate_contract),
             "budget": {"native_limit": 96 if planner == "capability" else 192, "campaign_limit": 290,
                        "released": 0, "worst_case_calls": len(nodes)}}
    value["plan_digest"] = _owner._digest(value, "plan_digest")
    return _owner.validate_plan(value)


def validate_plan(_owner, plan):
    _owner._keys(plan, "schema_version protocol run_id planner manifest dimensions obligations dependency_edges nodes candidate_contract budget plan_digest", "plan")
    _owner._require(plan["schema_version"] == _owner.PLAN and plan["protocol"] == _owner.PROTOCOL
             and plan["plan_digest"] == _owner._digest(plan, "plan_digest")
             and plan["planner"] in {"capability", "mvg"}, "plan.identity")
    manifest = plan["manifest"]
    _owner._require(manifest.get("schema_version") == _owner.MANIFEST and manifest.get("manifest_digest") == _owner._digest(manifest, "manifest_digest")
             and manifest["run_id"] == plan["run_id"], "plan.manifest")
    _owner._strings(plan["dimensions"], "dimensions")
    labels = [c["label"] for c in manifest["candidates"]]
    _owner._strings(labels, "candidate.labels")
    segments, material, global_ids, obligations = _plan_obligation_denominators._verify_plan_obligation_denominators(_owner, plan, manifest)
    nodes = _plan_node_denominators._verify_segmented_plan_node_order(_owner,
        plan, manifest, labels, segments, material, global_ids, obligations,
    )
    _owner._keys(plan["budget"], "native_limit campaign_limit released worst_case_calls", "budget")
    expected = {"native_limit": 96 if plan["planner"] == "capability" else 192, "campaign_limit": 290,
                "released": 0, "worst_case_calls": len(nodes)}
    # A pure plan knows protocol ceilings, not current financial liabilities.
    # Genuine pre-plan/born/every-reserve owners enforce actual remaining funds.
    _owner._require(_owner._same(plan["budget"], expected) and len(nodes) <= min(expected["native_limit"], expected["campaign_limit"]), "budget.worst_case")
    import _b_route_segmented_candidates as products
    products.validate_contract(plan)
    return _owner.deepcopy(plan)
