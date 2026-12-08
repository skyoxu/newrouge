"""Stage5 obligations flow coverage."""

from __future__ import annotations

from typing import Any


def _verify_required_flow_coverage(
    _owner, bound_manifest_flows, bound_manifest_tests, bound_manifests, covered_flows_in_obls,
    covered_reqs_in_obls, covered_tests_in_obls, expanded_required_flows, expanded_required_tests,
    hit_flows, hit_manifest_paths, impact_mode, is_flow_plan, plan, plan_disp_flows,
    plan_flow_reqs, plan_id, plan_mapped_flows, plan_route_flows, req_obligations, scope_id,
    tests_by_flow_in_obls,
):
    required_flows = plan_disp_flows | plan_route_flows | plan_mapped_flows | hit_flows | expanded_required_flows
    requires_mvg_manifest = is_flow_plan or bool(required_flows) or bool(hit_manifest_paths)

    # Resolve Story 2.6 canonical single-flow plan IDs (e.g. FLOW-<hex>) to the bound MVG manifest
    # flow matching scope_id when the obligation explicitly covers both (zero test narrowing).
    plan_flow_to_manifest_flow: dict[str, str] = {}
    plan_flow_defs = plan.get("definitions", {}).get("flows", [])
    if len(plan_flow_defs) == 1 and scope_id in bound_manifest_flows:
        sole_plan_fid = plan_flow_defs[0]["id"]
        if sole_plan_fid not in bound_manifest_flows and any(
            ospec["category"] != "out_of_scope_future"
            and sole_plan_fid in ospec["flow_ids"]
            and scope_id in ospec["flow_ids"]
            for ospec in req_obligations
        ):
            plan_flow_to_manifest_flow[sole_plan_fid] = scope_id

    def _manifest_flow_entry(fid: str) -> dict[str, Any] | None:
        if fid in bound_manifest_flows:
            return bound_manifest_flows[fid]
        mapped = plan_flow_to_manifest_flow.get(fid)
        return bound_manifest_flows.get(mapped) if mapped else None

    if requires_mvg_manifest:
        _require_complete_manifest_scope(_owner,
            bound_manifests, plan_id, impact_mode, required_flows, hit_manifest_paths, bound_manifest_flows, covered_flows_in_obls, covered_tests_in_obls, bound_manifest_tests, _manifest_flow_entry,
        )
        _require_complete_manifest_test_coverage(_owner,
            required_flows, _manifest_flow_entry, tests_by_flow_in_obls, expanded_required_tests, covered_tests_in_obls, plan_flow_reqs, covered_reqs_in_obls, plan_id,
        )
    return plan_flow_to_manifest_flow, required_flows, requires_mvg_manifest


def _require_complete_manifest_scope(
    _owner, bound_manifests, plan_id, impact_mode, required_flows, hit_manifest_paths,
    bound_manifest_flows, covered_flows_in_obls, covered_tests_in_obls, bound_manifest_tests,
    _manifest_flow_entry,
):
    _owner._require(
        bool(bound_manifests),
        "at least one valid bound MVG manifest_ref for Flow, handoff/integration, or Flow-impacted Task",
        {"plan_id": plan_id, "impact_mode": impact_mode, "required_flows": sorted(required_flows)},
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
        entity_id=plan_id,
        return_stage="5",
    )
    # All hit/cumulative manifests must be bound in manifest_refs (no silent omission).
    missing_hit_manifests = sorted(hit_manifest_paths - set(bound_manifests))
    _owner._require(
        not missing_hit_manifests,
        "every impacted or expanded cumulative manifest bound in manifest_refs",
        {"missing_manifests": missing_hit_manifests},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="5",
    )
    # Every required flow must exist in bound manifests (or map cleanly via single-flow canonical alias)
    # AND be covered by obligations AND cover all its tests.
    missing_in_manifest = sorted(fid for fid in required_flows if _manifest_flow_entry(fid) is None)
    _owner._require(
        not missing_in_manifest,
        "every required/impacted flow declared in bound MVG manifest(s)",
        {"missing_flows": missing_in_manifest, "bound_manifest_flows": sorted(bound_manifest_flows)},
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=plan_id,
        return_stage="5",
    )
    missing_flow_obls = sorted(required_flows - covered_flows_in_obls)
    _owner._require(
        not missing_flow_obls,
        "every required/impacted/expanded flow covered by Stage-5 obligation (no narrowing)",
        {"uncovered_flows": missing_flow_obls, "impact_mode": impact_mode},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="5",
    )
    # Every test_id declared on obligations must exist in bound manifests.
    unknown_tests = sorted(covered_tests_in_obls - set(bound_manifest_tests))
    _owner._require(
        not unknown_tests,
        "every obligation test_id exists in bound MVG manifest tests inventory",
        {"unknown_test_ids": unknown_tests},
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=plan_id,
        return_stage="5",
    )


def _require_complete_manifest_test_coverage(
    _owner, required_flows, _manifest_flow_entry, tests_by_flow_in_obls, expanded_required_tests,
    covered_tests_in_obls, plan_flow_reqs, covered_reqs_in_obls, plan_id,
):
    for fid in sorted(required_flows):
        mflow = _manifest_flow_entry(fid)
        assert mflow is not None
        expected_tests = set(mflow["test_ids"])
        actual_tests = tests_by_flow_in_obls.get(fid, set())
        missing_tests = sorted(expected_tests - actual_tests)
        _owner._require(
            not missing_tests,
            f"complete manifest test coverage for flow {fid} (no omitted tests)",
            {"flow_id": fid, "missing_test_ids": missing_tests, "covered_test_ids": sorted(actual_tests)},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=fid,
            return_stage="5",
        )
    if expanded_required_tests:
        missing_exp_tests = sorted(expanded_required_tests - covered_tests_in_obls)
        _owner._require(
            not missing_exp_tests,
            "complete cumulative manifest test coverage under conservative expansion (no narrowing)",
            {"missing_test_ids": missing_exp_tests},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=plan_id,
            return_stage="5",
        )
    # Every flow-disposed requirement in plan must be bound to an obligation.
    missing_flow_reqs = sorted(plan_flow_reqs - covered_reqs_in_obls)
    _owner._require(
        not missing_flow_reqs,
        "every Flow-disposed requirement covered by Stage-5 obligations",
        {"uncovered_requirements": missing_flow_reqs},
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=plan_id,
        return_stage="5",
    )
