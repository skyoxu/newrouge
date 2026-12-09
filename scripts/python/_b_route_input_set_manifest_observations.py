"""Input set manifest observations."""

from __future__ import annotations

import _b_route_input_set_manifest_reference_items as _manifest_reference_items


def _observe_verified_manifest_flows(
    _owner,
    manifest_obs_by_rel,
    manifest_committed_by_rel,
    root_path,
    observations,
    master_tasks,
    entity_id,
    candidate_overlay,
    items,
    applicable_flows_from_bindings,
    aliased_manifest_flows,
    task_id,
    flow_peer_task_ids,
    extra_contract_refs,
):
    covered_manifest_flows: set[str] = set()
    manifest_flows_by_rel: dict[str, set[str]] = {}
    for m_rel in sorted(manifest_obs_by_rel):
        m_raw, m_raw_dg = manifest_obs_by_rel[m_rel]
        combined_committed = all(manifest_committed_by_rel[m_rel])
        m_doc, m_sha = _owner._validate_mvg_manifest_decoupled(
            root=root_path,
            manifest_rel=m_rel,
            manifest_raw=m_raw,
            observations=observations,
            master_tasks=master_tasks,
            entity_id=entity_id,
            candidate_overlay=None if combined_committed else candidate_overlay,
        )
        m_norm_payload = {
            "manifest_sha256": m_sha,
            "document": m_doc,
        }
        items[("mvg_manifest", m_rel)] = _owner._make_item(
            category="mvg_manifest",
            locator=m_rel,
            raw_digest=m_raw_dg,
            normalization_mode="mvg_manifest_normalized",
            codec_version=_owner.codec.CODEC_VERSION,
            normalized_digest=_owner.codec.canonical_digest(m_norm_payload),
            return_stage="5",
            committed=combined_committed,
            details={
                "path": m_rel,
                "mvg_id": m_doc["mvg_id"],
                "manifest_sha256": m_sha,
                "flow_ids": [f["id"] for f in m_doc["flows"]],
            },
        )
        m_flow_set: set[str] = set()
        for flow in m_doc["flows"]:
            m_flow_set.add(flow["id"])
            covered_manifest_flows.add(flow["id"])
            if flow["id"] in applicable_flows_from_bindings or flow["id"] in aliased_manifest_flows:
                for ftid in flow["task_ids"]:
                    if ftid != task_id:
                        flow_peer_task_ids.add(ftid)
                for edge in flow["handoffs"]:
                    extra_contract_refs.append(edge["contract_ref"])
                    for role_key in ("producer_task", "consumer_task", "owner_task"):
                        etid = edge[role_key]
                        if etid != task_id:
                            flow_peer_task_ids.add(etid)
        manifest_flows_by_rel[m_rel] = m_flow_set
    return manifest_flows_by_rel


def _verify_bound_stage5_flow_coverage(
    _owner,
    effective_bindings,
    binding_flows_by_plan,
    effective_dispositions,
    binding_manifest_paths_by_plan,
    entity_id,
    manifest_flows_by_rel,
    plan_flow_aliases_by_plan,
):
    for pid in sorted(effective_bindings):
        bref, _braw, bdoc, _mapping, _is_comm = effective_bindings[pid]
        b_stage = bdoc["stage"]
        b_flows = binding_flows_by_plan.get(pid, set())
        b_has_flow_disp = any(
            d["plan_id"] == pid and d["disposition"] == "flow"
            for d in effective_dispositions
        )
        b_mpaths = binding_manifest_paths_by_plan.get(pid, set())
        if b_stage == "5" and (b_has_flow_disp or b_flows) and not b_mpaths:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="at least one valid MVG manifest_ref for Stage-5 Flow-disposed binding",
                actual={"plan_id": pid, "applicable_flows": sorted(b_flows)},
                resume_ref=bref["path"],
            )
        if b_mpaths and b_flows:
            b_covered = set().union(*(manifest_flows_by_rel.get(p, set()) for p in b_mpaths))
            pid_aliases = plan_flow_aliases_by_plan.get(pid, {})
            missing_flows = sorted(
                fid
                for fid in b_flows
                if fid not in b_covered and pid_aliases.get(fid) not in b_covered
            )
            if missing_flows:
                _owner._fail(
                    _owner.codec.ReasonCode.MAPPING_MISMATCH,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="every applicable flow covered by bound MVG manifest(s)",
                    actual={
                        "plan_id": pid,
                        "missing_flows": missing_flows,
                        "covered_flows": sorted(b_covered),
                    },
                    resume_ref=sorted(b_mpaths)[0],
                )


def _observe_other_verification_items(
    _owner,
    other_verif_refs_collected,
    observations,
    sealed_digests,
    items,
    sealed_log_paths,
    entity_id,
    candidate_overlay,
):
    for oref, is_committed in other_verif_refs_collected:
        _owner._observe_owned_ref_items(
            oref,
            observations=observations,
            sealed_digests=sealed_digests,
            allow_sealed_logs=is_committed,
            category="other_verification",
            return_stage="5",
            committed=is_committed,
            items=items,
            sealed_log_paths=sealed_log_paths,
            entity_id=entity_id,
            candidate_overlay=candidate_overlay if not is_committed else None,
        )


def _observe_governed_manifest_and_other_evidence(
    _owner,
    root_path,
    task_id,
    observations,
    entity_id,
    master_tasks,
    candidate_overlay,
    effective_bindings,
    manifest_refs_collected,
    other_verif_refs_collected,
    applicable_flows_from_bindings,
    binding_flows_by_plan,
    flow_peer_task_ids,
    items,
    sealed_digests,
    sealed_log_paths,
    effective_dispositions,
    loaded_plans,
    catalog,
    extra_contract_refs,
):
    manifest_obs_by_rel, manifest_committed_by_rel, binding_manifest_paths_by_plan = _manifest_reference_items._observe_bound_manifest_refs(_owner,
        manifest_refs_collected, observations, sealed_digests, sealed_log_paths, entity_id, candidate_overlay,
    )
    plan_flow_aliases_by_plan, aliased_manifest_flows = _manifest_reference_items._resolve_binding_manifest_flow_aliases(_owner,
        effective_bindings, loaded_plans, catalog, binding_flows_by_plan,
    )
    manifest_flows_by_rel = _observe_verified_manifest_flows(_owner,
        manifest_obs_by_rel, manifest_committed_by_rel, root_path, observations, master_tasks,
        entity_id, candidate_overlay, items, applicable_flows_from_bindings, aliased_manifest_flows,
        task_id, flow_peer_task_ids, extra_contract_refs,
    )
    _verify_bound_stage5_flow_coverage(_owner,
        effective_bindings, binding_flows_by_plan, effective_dispositions, binding_manifest_paths_by_plan,
        entity_id, manifest_flows_by_rel, plan_flow_aliases_by_plan,
    )
    _observe_other_verification_items(_owner,
        other_verif_refs_collected, observations, sealed_digests, items, sealed_log_paths, entity_id, candidate_overlay,
    )
