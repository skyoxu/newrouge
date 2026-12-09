"""Task resolver applicable requirement disposition."""

from __future__ import annotations

from _b_route_task_resolver_applicable_state import ApplicableTaskClosure
from typing import Any
import _b_route_task_resolver_applicable_membership as _applicable_membership


def _observe_applicable_requirement_authority(_owner, state: ApplicableTaskClosure, target_plan_ref, verif, disp, evidence_refs):
    if disp == "flow":
        fid = verif["flow_id"]
        _applicable_membership._validate_applicable_flow_owner(_owner, state, fid, resume_ref=target_plan_ref["path"])
        state.applicable_flow_ids.add(fid)
    elif disp == "other_verification":
        if (
            not verif.get("rationale")
            or not verif.get("sink_id")
            or not verif.get("verification_ref")
            or ("other_verification", verif["verification_ref"]) not in evidence_refs
        ):
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="complete other_verification rationale, sink_id, and resolved verification_ref",
                actual=verif,
                resume_ref=target_plan_ref["path"],
            )
        _owner._observe_non_log_owned_ref(
            evidence_refs[("other_verification", verif["verification_ref"])],
            state.observations,
        )
    elif disp == "deferred":
        if (
            not verif.get("rationale")
            or not verif.get("authority_ref")
            or ("authority", verif["authority_ref"]) not in evidence_refs
        ):
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="complete deferred rationale and resolved authority_ref",
                actual=verif,
                resume_ref=target_plan_ref["path"],
            )
        _owner._observe_non_log_owned_ref(
            evidence_refs[("authority", verif["authority_ref"])],
            state.observations,
        )


def _verify_applicable_requirement_evidence(
    _owner, state: ApplicableTaskClosure, target_plan_ref, req_id, t_plan_id, t_plan_rev, verif,
    disp, evidence_refs, route_memberships_by_req, req_evidence_by_id,
):
    for ev_id in verif["evidence_ids"]:
        ev_row = req_evidence_by_id.get(ev_id)
        if ev_row is None or ev_row.get("requirement_id") != req_id:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="declared requirement_evidence entry matching evidence_id",
                actual={"plan_id": t_plan_id, "requirement_id": req_id, "evidence_id": ev_id},
                resume_ref=target_plan_ref["path"],
            )
        ev_owned = evidence_refs.get((ev_row["kind"], ev_row["source_ref"]))
        if ev_owned is not None:
            _owner._observe_non_log_owned_ref(ev_owned, state.observations)

    for route_fid in route_memberships_by_req.get(req_id, []):
        _applicable_membership._validate_applicable_flow_owner(_owner, state, route_fid, resume_ref=target_plan_ref["path"])
        state.applicable_flow_ids.add(route_fid)

    disp_key = (t_plan_id, t_plan_rev, req_id)
    if disp_key not in state.seen_dispositions:
        state.seen_dispositions.add(disp_key)
        state.dispositions_by_kind[disp] += 1
        state.dispositions.append(
            {
                "plan_id": t_plan_id,
                "plan_revision": t_plan_rev,
                "requirement_id": req_id,
                "disposition": disp,
                "flow_id": verif["flow_id"],
                "rationale": verif["rationale"],
                "sink_id": verif["sink_id"],
                "verification_ref": verif["verification_ref"],
                "authority_ref": verif["authority_ref"],
                "evidence_ids": sorted(verif["evidence_ids"]),
                "route_flow_ids": sorted(set(route_memberships_by_req.get(req_id, []))),
            }
        )


def _validate_applicable_requirement(
    _owner, state: ApplicableTaskClosure, target_plan_ref: dict[str, Any],
    target_plan_doc: dict[str, Any], req_id: str,
):
    t_plan_id = target_plan_doc["plan_id"]
    t_plan_rev = target_plan_doc["revision"]
    idx = _applicable_membership._applicable_plan_index(_owner, state, target_plan_ref, target_plan_doc)
    req_defs = idx["req_defs"]
    verif_map = idx["verif_map"]
    evidence_refs = idx["evidence_refs"]
    route_memberships_by_req = idx["route_memberships_by_req"]
    req_evidence_by_id = idx["req_evidence_by_id"]

    state.applicable_req_ids.add(req_id)
    if req_id not in req_defs or req_id not in verif_map:
        _owner._fail(
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="committed requirement and requirement_verification disposition",
            actual={"plan_id": t_plan_id, "requirement_id": req_id},
            resume_ref=target_plan_ref["path"],
        )
    verif = verif_map[req_id]
    disp = verif["disposition"]
    if disp not in state.dispositions_by_kind:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ENUM,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="known requirement_verification disposition",
            actual=disp,
            resume_ref=target_plan_ref["path"],
        )
    if disp == "source_gap":
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="resolved disposition (flow|other_verification|deferred); source_gap blocks execution",
            actual={"plan_id": t_plan_id, "requirement_id": req_id, "disposition": disp},
            resume_ref=target_plan_ref["path"],
        )
    _observe_applicable_requirement_authority(_owner, state, target_plan_ref, verif, disp, evidence_refs)
    _verify_applicable_requirement_evidence(_owner,
        state, target_plan_ref, req_id, t_plan_id, t_plan_rev, verif, disp,
        evidence_refs, route_memberships_by_req, req_evidence_by_id,
    )
