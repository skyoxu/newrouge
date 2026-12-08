"""Task resolver applicable binding inventory."""

from __future__ import annotations

from _b_route_task_resolver_applicable_state import ApplicableTaskClosure
from typing import Any
import _b_route_task_resolver_applicable_membership as _applicable_membership
import _b_route_task_resolver_applicable_requirement_disposition as _applicable_requirement_disposition


def _collect_applicable_binding_targets(_owner, state: ApplicableTaskClosure, binding_ref, binding_doc, mapping, plan_id):
    obl_map = {row["id"]: row for row in binding_doc["obligations"]}
    mapped_reqs = list(mapping["requirement_ids"])
    mapped_flows = list(mapping["flow_ids"])
    mapped_obls = list(mapping["obligation_ids"])

    for obl_id in mapped_obls:
        if obl_id not in obl_map:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="declared binding obligation",
                actual=obl_id,
                resume_ref=binding_ref["path"],
            )
        obl = obl_map[obl_id]
        state.task_binding_entries.append(obl)
        for vref in obl.get("verification_refs", []):
            _owner._observe_non_log_owned_ref(vref, state.observations)
        obl_key = (plan_id, binding_doc["binding_revision"], obl["id"])
        if obl_key not in state.seen_obligations:
            state.seen_obligations[obl_key] = {
                "plan_id": plan_id,
                "binding_revision": binding_doc["binding_revision"],
                "binding_stage": binding_doc["stage"],
                **_owner.deepcopy(obl),
            }
        for req_id in obl["requirement_ids"]:
            if req_id not in mapped_reqs:
                mapped_reqs.append(req_id)
        for flow_id in obl["flow_ids"]:
            if flow_id not in mapped_flows:
                mapped_flows.append(flow_id)

    for obj in binding_doc["implementation_objects"]:
        if state.task_id in obj["responsible_task_ids"]:
            state.task_binding_entries.append(obj)
            obj_key = (plan_id, binding_doc["binding_revision"], obj["id"])
            if obj_key not in state.seen_impl_objects:
                state.seen_impl_objects[obj_key] = {
                    "plan_id": plan_id,
                    "binding_revision": binding_doc["binding_revision"],
                    "binding_stage": binding_doc["stage"],
                    **_owner.deepcopy(obj),
                }
    return mapped_reqs, mapped_flows


def _gather_applicable_binding_entries(_owner, state: ApplicableTaskClosure):
    state.dispositions: list[dict[str, Any]] = []
    state.applicable_flow_ids: set[str] = set()
    state.applicable_req_ids: set[str] = set()
    state.seen_obligations: dict[tuple[str, int, str], dict[str, Any]] = {}
    state.seen_impl_objects: dict[tuple[str, int, str], dict[str, Any]] = {}
    state.task_binding_entries: list[Any] = []
    state.dispositions_by_kind = {"flow": 0, "other_verification": 0, "deferred": 0, "source_gap": 0}
    state.seen_dispositions: set[tuple[str, int, str]] = set()
    state.plan_indexes: dict[str, dict[str, Any]] = {}

    for binding_ref, binding_doc, mapping in state.active_bindings:
        plan_ref = binding_doc["plan_ref"]
        plan_doc = _applicable_membership._load_applicable_plan(_owner, state, plan_ref)
        plan_id = plan_doc["plan_id"]
        plan_rev = plan_doc["revision"]
        state.task_binding_entries.append(mapping)
        mapped_reqs, mapped_flows = _collect_applicable_binding_targets(_owner,
            state, binding_ref, binding_doc, mapping, plan_id,
        )

        if not mapped_reqs and not mapped_flows:
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="committed plan requirement disposition or flow definition; free-text N/A labels never grant exemption",
                actual={
                    "binding_path": binding_ref["path"],
                    "requirement_ids": mapped_reqs,
                    "flow_ids": mapped_flows,
                    "detected_non_authoritative_labels": state.task_na_labels,
                },
                resume_ref=binding_ref["path"],
            )

        cross_plan_reqs: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        for flow_id in mapped_flows:
            owner, owner_plan, flow_def = _applicable_membership._validate_applicable_flow_owner(_owner, state, flow_id, resume_ref=binding_ref["path"])
            state.applicable_flow_ids.add(flow_id)
            for freq_id in flow_def.get("requirement_ids", []):
                if owner_plan["plan_id"] == plan_id and owner_plan["revision"] == plan_rev:
                    if freq_id not in mapped_reqs:
                        mapped_reqs.append(freq_id)
                else:
                    cross_plan_reqs.append((owner["plan_ref"], owner_plan, freq_id))

        for req_id in mapped_reqs:
            _applicable_requirement_disposition._validate_applicable_requirement(_owner, state, plan_ref, plan_doc, req_id)
        for owner_pref, owner_pdoc, freq_id in cross_plan_reqs:
            _applicable_requirement_disposition._validate_applicable_requirement(_owner, state, owner_pref, owner_pdoc, freq_id)
