"""Segmented candidates candidate materials."""

from __future__ import annotations

import _b_route_segmented_candidates_candidate_product_assembly as _candidate_product_assembly


def materials_for_node(_owner, root, run_dir, plan, node, prefix):
    core = _owner._core()
    if plan["candidate_contract"] is None:
        return []
    results = core.verify_completed_prefix(root, plan, prefix)
    nodes = {n["node_id"]: n for n in plan["nodes"]}
    ancestors, pending = set(), list(node["dependencies"])
    while pending:
        parent = pending.pop()
        if parent not in ancestors:
            ancestors.add(parent)
            pending.extend(nodes[parent]["dependencies"])
    if node["phase"] == "generation" and not ancestors:
        return []
    import _b_route_segmented_runtime as runtime
    context = runtime.candidate_context(root, run_dir, plan)
    runtime.verify_candidate_context(root, context)
    core._require(context["frozen"]["input_identity"] == plan["candidate_contract"]["source_input_identity"], "candidate.actual_frozen_input")
    products = []
    for label in node["candidate_labels"]:
        _candidate_product_assembly._assemble_candidate_owned_product(_owner,
            core, plan, node, results, nodes, ancestors, label, context, products,
        )
    runtime.verify_candidate_context(root, context)
    core.verify_completed_prefix(root, plan, prefix)
    return products
