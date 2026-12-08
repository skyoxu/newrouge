"""Verification scope baseline regressions."""

from __future__ import annotations


def _guard_reclassification(_owner, ctx: _Ctx, index: _Index) -> None:
    """Reject planned/future reclassification of active baseline Flows or implemented baseline regressions."""
    for fid in sorted(index.baseline_active_flows):
        planned = sorted(index.flows[fid]["planned_in"])
        if planned:
            raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                       "active baseline Flow is never reclassified as planned by a manifest candidate",
                       {"flow_id": fid, "declared_planned_in": planned}, entity=f"flow:{fid}")
    for test_id in sorted(index.baseline_impl_tests):
        downgraded = sorted(e["manifest"] for e in index.tests.get(test_id, []) if not _owner._impl(e["doc"]))
        if downgraded:
            raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                       "implemented baseline regression test is never reclassified as planned",
                       {"test_id": test_id, "declared_planned_in": downgraded}, entity=f"test:{test_id}")
    for fid in sorted(index.flows):
        for entry in index.flows[fid]["entries"]:
            if not _owner._planned_flow(entry["doc"]):
                continue
            owned = sorted(set(entry["test_ids"]) & index.baseline_impl_tests)
            if owned:
                raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                           "a planned/future Flow never owns implemented cumulative baseline regression tests",
                           {"flow_id": fid, "declared_planned_in": entry["manifest"], "test_ids": owned},
                           entity=f"flow:{fid}")
    for obl in index.binding_obligations:
        if obl["category"] == "existing_required":
            planned = sorted(f for f in obl["flow_ids"] if f in index.flows and index.flows[f]["planned_in"])
            if planned:
                raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                           "a Flow bound by a Stage-5 existing_required obligation is never marked planned/future",
                           {"binding_obligation": f"{obl['plan_id']}:{obl['id']}", "flow_ids": planned},
                           entity=f"binding_obligation:{obl['plan_id']}:{obl['id']}")
    for obl in index.binding_obligations:
        if obl["category"] != "out_of_scope_future" and not obl["future_flow_ids"]:
            continue
        future_flows = set(obl["future_flow_ids"]) | (set(obl["flow_ids"]) if obl["category"] == "out_of_scope_future"
                                                      else set())
        hit_flows = sorted(future_flows & index.baseline_active_flows)
        hit_tests = sorted(set(obl["test_ids"]) & index.baseline_impl_tests) \
            if obl["category"] == "out_of_scope_future" else []
        if hit_flows or hit_tests:
            raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                       "existing_required baseline Flow/test is never downgraded to out_of_scope_future in a binding",
                       {"binding_obligation": f"{obl['plan_id']}:{obl['id']}", "flow_ids": hit_flows,
                        "test_ids": hit_tests}, entity=f"binding_obligation:{obl['plan_id']}:{obl['id']}")
