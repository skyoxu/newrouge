"""Verification scope test classification."""

from __future__ import annotations

import _b_route_verification_scope_test_evidence as _test_evidence


def _test_obligation(_owner, self, test_id):
    ctx, index = self.ctx, self.index
    flows = set(index.test_flows.get(test_id, set()))
    tasks: set[int] = set()
    reqs: set[str] = set()
    for fid in flows:
        tasks |= self.flow_tasks(fid)
        reqs |= self.flow_requirements(fid)
    categories = set()
    bound_flows: set[str] = set()
    for obl in index.binding_obligations:
        if test_id in obl["test_ids"]:
            reqs |= set(obl["requirement_ids"])
            bound_flows |= set(obl["flow_ids"])
            if obl["category"]:
                categories.add(obl["category"])
    stage5_baseline = bool(bound_flows & index.baseline_active_flows)
    entries = index.tests.get(test_id, [])
    impl_entries = sorted((e for e in entries if _owner._impl(e["doc"])), key=lambda e: (not e["baseline"], e["manifest"]))
    ordered = impl_entries or sorted(entries, key=lambda e: (not e["baseline"], e["manifest"]))
    preferred = ordered[0] if ordered else None
    reasons: list[str] = []
    in_scope = bool(flows & self.scope["flows"])
    if test_id in index.baseline_impl_tests:
        tier = "existing_required"
        reasons.append("cumulative_baseline_implemented_regression")
    elif "existing_required" in categories:
        tier = "existing_required"
        reasons.append("stage5_existing_required")
    elif stage5_baseline:
        tier = "existing_required"
        reasons.append("stage5_bound_test_on_active_baseline_flow")
    elif in_scope or "current_new" in categories:
        tier = "current_new"
        reasons.append("current_delivery_boundary" if in_scope else "stage5_current_new")
    else:
        tier = "out_of_scope_future"
        reasons.append("impacted_outside_current_delivery_without_baseline_regression")
    if test_id in self.impacted["impacted_tests"]:
        reasons.append("impacted_by_change_roots")
    evidence, level, descriptor, missing = _test_evidence._measure_scope_test_evidence(_owner,
        self, ctx, test_id, flows, tasks, tier, entries, impl_entries, preferred,
    )
    return _test_evidence._finish_scope_test_obligation(_owner,
        self, ctx, index, test_id, flows, tasks, reqs, categories, stage5_baseline,
        entries, preferred, tier, reasons, evidence, level, descriptor, missing,
    )
