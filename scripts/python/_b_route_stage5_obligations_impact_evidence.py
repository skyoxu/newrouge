"""Stage5 obligations impact evidence."""

from __future__ import annotations


def _derive_flow_impact(
    _owner, all_manifests, impact, is_flow_plan, plan_id, reverse_impact_known, touched_chains,
    touched_paths, unknown_reason,
):
    hit_flows: set[str] = set()
    hit_manifest_paths: set[str] = set()
    expanded_required_flows: set[str] = set()
    expanded_required_tests: set[str] = set()
    impact_mode = "direct_flow" if is_flow_plan else "non_flow_zero_impact"

    def _scan_direct_impact() -> None:
        matched_chains: set[str] = set()
        for m_rel, m_doc in all_manifests.items():
            rec = _owner.mvg_manifest.recommend(m_doc, touched_paths, unknown_reason="")
            matched_in_m = set(rec["matched_flows"])
            for flow in m_doc["flows"]:
                flow_hit = False
                if flow["id"] in touched_chains:
                    flow_hit = True
                    matched_chains.add(flow["id"])
                for ftid in flow["task_ids"]:
                    t_tok = f"task:{ftid}"
                    if t_tok in touched_chains:
                        flow_hit = True
                        matched_chains.add(t_tok)
                for edge in flow["handoffs"]:
                    if edge["contract_ref"] in touched_chains:
                        flow_hit = True
                        matched_chains.add(edge["contract_ref"])
                if flow_hit:
                    matched_in_m.add(flow["id"])
            if matched_in_m:
                hit_flows.update(matched_in_m)
                hit_manifest_paths.add(m_rel)
        unmatched_chains = sorted(touched_chains - matched_chains)
        _owner._require(
            not unmatched_chains,
            "bound MVG manifest covering every touched_consumer_chains entry",
            unmatched_chains,
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=plan_id,
            return_stage="5",
        )

    impact_mode = _decide_cumulative_flow_expansion(_owner,
        is_flow_plan, impact, plan_id, reverse_impact_known, unknown_reason, hit_flows, hit_manifest_paths, expanded_required_flows, expanded_required_tests, all_manifests, impact_mode, touched_paths, touched_chains, _scan_direct_impact,
    )
    return expanded_required_flows, expanded_required_tests, hit_flows, hit_manifest_paths, impact_mode


def _decide_cumulative_flow_expansion(
    _owner, is_flow_plan, impact, plan_id, reverse_impact_known, unknown_reason, hit_flows,
    hit_manifest_paths, expanded_required_flows, expanded_required_tests, all_manifests,
    impact_mode, touched_paths, touched_chains, _scan_direct_impact,
):
    if not is_flow_plan:
        if reverse_impact_known is False or bool(unknown_reason):
            # Unknown reverse impact: MUST conservatively expand to full cumulative manifest scope (no waiting for Epic 4).
            _owner._require(
                bool(all_manifests),
                "cumulative MVG manifest for conservative full-scope expansion when reverse impact is unknown",
                {"reverse_impact_known": reverse_impact_known, "unknown_impact_reason": unknown_reason},
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                entity_id=plan_id,
                return_stage="5",
            )
            impact_mode = "conservative_full_cumulative_expansion"
            for m_rel, m_doc in all_manifests.items():
                hit_manifest_paths.add(m_rel)
                for flow in m_doc["flows"]:
                    expanded_required_flows.add(flow["id"])
                for test in m_doc["tests"]:
                    expanded_required_tests.add(test["id"])
        elif reverse_impact_known is None:
            _owner._fail(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                "explicit impact_analysis.reverse_impact_known (true with zero-impact proof, or false with cumulative manifest expansion)",
                {"plan_id": plan_id, "impact_analysis": impact},
                entity_id=plan_id,
                return_stage="5",
            )
        else:
            # reverse_impact_known is True: run _mvg_manifest.recommend + consumer chain check across all known manifests.
            _scan_direct_impact()
            if hit_flows:
                impact_mode = "non_flow_touches_flow_regression"
    else:
        # Flow plan: also honor conservative expansion if reverse_impact_known is explicitly False!
        if reverse_impact_known is False or bool(unknown_reason):
            _owner._require(
                bool(all_manifests),
                "cumulative MVG manifest for conservative full-scope expansion",
                {"reverse_impact_known": reverse_impact_known, "unknown_impact_reason": unknown_reason},
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                entity_id=plan_id,
                return_stage="5",
            )
            impact_mode = "flow_plus_conservative_full_expansion"
            for m_rel, m_doc in all_manifests.items():
                hit_manifest_paths.add(m_rel)
                for flow in m_doc["flows"]:
                    expanded_required_flows.add(flow["id"])
                for test in m_doc["tests"]:
                    expanded_required_tests.add(test["id"])
        elif touched_paths or touched_chains:
            _scan_direct_impact()
    return impact_mode


def _prepare_impact(
    _owner, conserved_task_ids, impact, plan, plan_verif_by_req, prior_binding, root, triplet,
    virtual_files,
):
    plan_flow_reqs = {rid for rid, v in plan_verif_by_req.items() if v["disposition"] == "flow"}
    plan_disp_flows = {v["flow_id"] for v in plan_verif_by_req.values() if v["disposition"] == "flow" and v["flow_id"]}
    plan_route_flows = {r["flow_id"] for r in plan["requirement_route_memberships"]}
    plan_mapped_flows = {fid for m in prior_binding["task_mappings"] for fid in m["flow_ids"]}
    plan_has_integration_owner = any("integration_only_owner" in m["roles"] for m in prior_binding["task_mappings"])
    is_flow_plan = bool(plan_flow_reqs or plan_disp_flows or plan_route_flows or plan_mapped_flows or plan_has_integration_owner)

    extracted_paths = _owner._collect_task_touched_paths(
        root=root,
        prior_binding=prior_binding,
        triplet=triplet,
        conserved_task_ids=conserved_task_ids,
        virtual_files=virtual_files,
    )
    touched_paths = sorted(
        extracted_paths
        | {_owner.codec.validate_reference_path(p) for p in (impact.get("touched_paths") or [])}
        | {_owner.codec.validate_reference_path(p) for p in (impact.get("touched_contracts") or [])}
        | {_owner.codec.validate_reference_path(p) for p in (impact.get("touched_tests") or [])}
    )
    touched_chains = set(impact.get("touched_consumer_chains") or [])
    unknown_reason = str(impact.get("unknown_impact_reason") or "").strip()
    reverse_impact_known = impact.get("reverse_impact_known")
    return (
        is_flow_plan, plan_disp_flows, plan_flow_reqs, plan_mapped_flows, plan_route_flows,
        reverse_impact_known, touched_chains, touched_paths, unknown_reason,
    )


def _validate_future_obligations(_owner, bound_required_flow_ids, expanded_required_flows, hit_flows, impact):
    future_specs = list(impact.get("future_obligations") or [])
    for fspec in future_specs:
        fid = fspec["flow_id"]
        _owner._require(
            not fspec.get("force_implement_now", False),
            "out_of_scope_future obligation must not force immediate implementation",
            {"flow_id": fid, "force_implement_now": True},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=fid,
            return_stage="5",
        )
        _owner._require(
            not fspec.get("claimed_passed", False),
            "out_of_scope_future obligation must not claim runtime pass",
            {"flow_id": fid, "claimed_passed": True},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=fid,
            return_stage="5",
        )
        _owner._require(
            fid not in bound_required_flow_ids and fid not in hit_flows and fid not in expanded_required_flows,
            "existing required or impacted flow cannot be downgraded to out_of_scope_future",
            {"flow_id": fid},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=fid,
            return_stage="5",
        )
    return future_specs
