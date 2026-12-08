"""Stage5 obligations manifest handoff roles."""

from __future__ import annotations


def _verify_cross_plan_flow_roles(
    _owner, bound_manifest_docs, covered_flows_in_obls, prior_binding, prior_binding_ref,
    required_flows, snapshot,
):
    mapping_by_tid = {m["task_id"]: m for m in prior_binding["task_mappings"]}
    for m_rel, m_doc in bound_manifest_docs.items():
        dedicated_owners = _owner.mvg_manifest._dedicated_integration_owner_task_ids(m_doc["flows"])
        declared_blockers = set(m_doc.get("coverage", {}).get("blocking_task_ids", []))
        self_locked_owners = sorted(dedicated_owners & declared_blockers)
        _owner._require(
            not self_locked_owners,
            "dedicated integration_only_owner must not be self-locked in coverage.blocking_task_ids",
            {"manifest": m_rel, "self_locked_owners": self_locked_owners},
            _owner.codec.ReasonCode.DIGEST_CYCLE,
            entity_id=m_rel,
            resume_ref=m_rel,
            return_stage="5",
        )
        for flow in m_doc["flows"]:
            if flow["id"] not in required_flows and flow["id"] not in covered_flows_in_obls:
                continue
            for edge in flow["handoffs"]:
                p_tid = edge["producer_task"]
                c_tid = edge["consumer_task"]
                o_tid = edge["owner_task"]
                c_ref = _owner.codec.validate_reference_path(edge["contract_ref"])
                c_raw = snapshot.read(c_ref, optional=True)
                _owner._require(
                    c_raw is not None and bool(c_raw.strip()),
                    f"existing non-empty handoff contract_ref {c_ref}",
                    {"flow_id": flow["id"], "contract_ref": c_ref},
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    entity_id=flow["id"],
                    resume_ref=c_ref,
                    return_stage="4",
                )
                if p_tid in mapping_by_tid:
                    _owner._require(
                        "producer" in mapping_by_tid[p_tid]["roles"],
                        f"producer role on task {p_tid} for handoff in flow {flow['id']}",
                        {"task_id": p_tid, "roles": mapping_by_tid[p_tid]["roles"]},
                        _owner.codec.ReasonCode.MAPPING_MISMATCH,
                        entity_id=str(p_tid),
                        resume_ref=prior_binding_ref["path"],
                        return_stage="5",
                    )
                if c_tid in mapping_by_tid:
                    _owner._require(
                        "consumer" in mapping_by_tid[c_tid]["roles"],
                        f"consumer role on task {c_tid} for handoff in flow {flow['id']}",
                        {"task_id": c_tid, "roles": mapping_by_tid[c_tid]["roles"]},
                        _owner.codec.ReasonCode.MAPPING_MISMATCH,
                        entity_id=str(c_tid),
                        resume_ref=prior_binding_ref["path"],
                        return_stage="5",
                    )
                if o_tid in mapping_by_tid:
                    o_roles = set(mapping_by_tid[o_tid]["roles"])
                    _owner._require(
                        bool(o_roles & {"integration_only_owner", "producer", "consumer"}),
                        f"valid owner role on task {o_tid} for handoff in flow {flow['id']}",
                        {"task_id": o_tid, "roles": sorted(o_roles)},
                        _owner.codec.ReasonCode.MAPPING_MISMATCH,
                        entity_id=str(o_tid),
                        resume_ref=prior_binding_ref["path"],
                        return_stage="5",
                    )
