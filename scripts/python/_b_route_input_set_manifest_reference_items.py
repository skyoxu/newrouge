"""Input set manifest reference items."""

from __future__ import annotations

from typing import Any


def _observe_bound_manifest_refs(
    _owner,
    manifest_refs_collected,
    observations,
    sealed_digests,
    sealed_log_paths,
    entity_id,
    candidate_overlay,
):
    manifest_temp_items: dict[tuple[str, str], dict[str, Any]] = {}
    manifest_obs_by_rel: dict[str, tuple[bytes, str]] = {}
    manifest_has_candidate: set[str] = set()
    manifest_committed_by_rel: dict[str, list[bool]] = {}
    binding_manifest_paths_by_plan: dict[str, set[str]] = {}
    for m_pid, mref, is_committed in manifest_refs_collected:
        obs_list = _owner._observe_owned_ref_items(
            mref,
            observations=observations,
            sealed_digests=sealed_digests,
            allow_sealed_logs=False,
            category="mvg_manifest",
            return_stage="5",
            committed=is_committed,
            items=manifest_temp_items,
            sealed_log_paths=sealed_log_paths,
            entity_id=entity_id,
            candidate_overlay=candidate_overlay if not is_committed else None,
        )
        for m_rel, m_raw, m_raw_dg in obs_list:
            if m_raw is None:
                continue
            if not is_committed:
                manifest_obs_by_rel[m_rel] = (m_raw, m_raw_dg)
                manifest_has_candidate.add(m_rel)
            elif m_rel not in manifest_has_candidate:
                manifest_obs_by_rel.setdefault(m_rel, (m_raw, m_raw_dg))
            manifest_committed_by_rel.setdefault(m_rel, []).append(bool(is_committed))
            binding_manifest_paths_by_plan.setdefault(m_pid, set()).add(m_rel)
    return manifest_obs_by_rel, manifest_committed_by_rel, binding_manifest_paths_by_plan


def _resolve_binding_manifest_flow_aliases(_owner, effective_bindings, loaded_plans, catalog, binding_flows_by_plan):
    plan_flow_aliases_by_plan: dict[str, dict[str, str]] = {}
    for pid in sorted(effective_bindings):
        _bref_a, _braw_a, bdoc_a, mapping_a, _isc_a = effective_bindings[pid]
        obl_map_a = {o["id"]: o for o in bdoc_a["obligations"]}
        aliases_for_pid: dict[str, str] = {}
        for oid_a in mapping_a["obligation_ids"]:
            aliases_for_pid.update(_owner._parse_stage5_flow_aliases(obl_map_a[oid_a].get("responsibility", "")))
        if pid in loaded_plans:
            p_flows_a = loaded_plans[pid][2].get("definitions", {}).get("flows", [])
            if len(p_flows_a) == 1:
                sole_fid = p_flows_a[0]["id"]
                if sole_fid not in aliases_for_pid:
                    human_scopes = [
                        sh["scope_id"]
                        for sh in catalog.get("scope_heads", [])
                        if ":" not in sh["scope_id"]
                        and any(
                            r.get("entity_id") == pid
                            for r in sh.get("plan_refs", []) + sh.get("binding_refs", [])
                        )
                    ]
                    if len(human_scopes) == 1:
                        aliases_for_pid[sole_fid] = human_scopes[0]
        if aliases_for_pid:
            plan_flow_aliases_by_plan[pid] = aliases_for_pid

    aliased_manifest_flows = {
        mfid
        for pid, amap in plan_flow_aliases_by_plan.items()
        for pfid, mfid in amap.items()
        if pfid in binding_flows_by_plan.get(pid, set())
    }
    return plan_flow_aliases_by_plan, aliased_manifest_flows
