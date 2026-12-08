"""Input set candidate binding mappings."""

from __future__ import annotations

from typing import Any


def _find_candidate_task_mapping(
    _owner,
    cand_doc,
    task_id,
    entity_id,
    cand_rel,
    master_tasks,
    views,
    plan_req_ids,
    verif_by_req,
    obl_ids,
    catalog_flow_ids,
    cand_plan_id,
):
    target_mapping: dict[str, Any] | None = None
    for mapping in cand_doc["task_mappings"]:
        mtid = mapping["task_id"]
        if mtid not in master_tasks:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="existing master task_id in candidate binding",
                actual=mtid,
                resume_ref=cand_rel,
            )
        for vref in mapping["view_refs"]:
            if views[vref["view"]].get(vref["business_id"]) != mtid:
                _owner._fail(
                    _owner.codec.ReasonCode.MAPPING_MISMATCH,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="exact master/view join for candidate binding view_ref",
                    actual=vref,
                    resume_ref=cand_rel,
                )
        if (
            not set(mapping["requirement_ids"]) <= plan_req_ids
            or not set(mapping["flow_ids"]) <= catalog_flow_ids
            or not set(mapping["obligation_ids"]) <= obl_ids
        ):
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="declared requirements, flows, and obligations in candidate task_mapping",
                actual=mtid,
                resume_ref=cand_rel,
            )
        if (
            not mapping["requirement_ids"]
            and not mapping["flow_ids"]
            and "integration_only_owner" not in mapping["roles"]
        ):
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="nonempty requirement_ids or flow_ids unless integration_only_owner role is declared",
                actual={"task_id": mtid, "roles": mapping["roles"]},
                resume_ref=cand_rel,
            )
        for req_id in mapping["requirement_ids"]:
            if verif_by_req.get(req_id, {}).get("disposition") == "source_gap":
                _owner._fail(
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="resolved disposition (flow|other_verification|deferred); source_gap disallowed in candidate binding",
                    actual={"plan_id": cand_plan_id, "task_id": mtid, "requirement_id": req_id, "disposition": "source_gap"},
                    resume_ref=cand_rel,
                )
        if mtid == task_id:
            target_mapping = mapping
    return target_mapping


def _validate_candidate_objects_and_obligations(
    _owner,
    cand_doc,
    mapped_tids,
    catalog_flow_ids,
    plan_req_ids,
    entity_id,
    cand_rel,
    verif_by_req,
    cand_plan_id,
):
    for obj in cand_doc["implementation_objects"]:
        if not set(obj["responsible_task_ids"]) <= mapped_tids:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="responsible_task_ids mapped in candidate binding",
                actual=obj["responsible_task_ids"],
                resume_ref=cand_rel,
            )
    for obl in cand_doc["obligations"]:
        if not set(obl["requirement_ids"]) <= plan_req_ids or not set(obl["flow_ids"]) <= catalog_flow_ids:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="declared plan requirements and catalog flows in candidate obligation",
                actual=obl["id"],
                resume_ref=cand_rel,
            )
        for req_id in obl["requirement_ids"]:
            if verif_by_req.get(req_id, {}).get("disposition") == "source_gap":
                _owner._fail(
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="resolved disposition (flow|other_verification|deferred); source_gap disallowed in candidate binding",
                    actual={"plan_id": cand_plan_id, "obligation_id": obl["id"], "requirement_id": req_id, "disposition": "source_gap"},
                    resume_ref=cand_rel,
                )
