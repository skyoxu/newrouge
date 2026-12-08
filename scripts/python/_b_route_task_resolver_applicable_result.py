"""Task resolver applicable result."""

from __future__ import annotations

from _b_route_task_resolver_applicable_state import ApplicableTaskClosure


def _check_applicable_operation_scopes(_owner, state: ApplicableTaskClosure):
    state.owning_scope_ids: set[str] = set()
    applicable_plan_keys = set(state.origin_plans) | {
        _owner.codec.canonical_digest(row["plan_ref"]) for row in state.sorted_resolved_definitions
    }
    applicable_binding_keys = set(state.origin_bindings)
    for head in state.catalog["scope_heads"]:
        head_plan_keys = {_owner.codec.canonical_digest(ref) for ref in head["plan_refs"]}
        head_binding_keys = {_owner.codec.canonical_digest(ref) for ref in head["binding_refs"]}
        if (head_plan_keys & applicable_plan_keys) or (head_binding_keys & applicable_binding_keys):
            state.owning_scope_ids.add(head["scope_id"])

    # Check overlap against unapplied prepared/reserved operations using business scopes ONLY.
    state.task_business_scopes = set(
        _owner.op_scope.resource_scopes(
            task_ids=[state.task_id],
            plan_ids=state.applicable_plan_ids,
            requirement_ids=sorted(state.applicable_req_ids),
            flow_ids=state.applicable_flow_closure,
            command_ids=state.applicable_command_ids,
            state_ids=state.applicable_state_ids,
        )
    )
    state.non_overlapping_ops = _owner._check_unapplied_overlap(
        state.unapplied_ops,
        task_business_scopes=state.task_business_scopes,
        owning_scope_ids=state.owning_scope_ids,
    )


def _build_applicable_task_result(_owner, state: ApplicableTaskClosure):
    has_non_flow = (state.dispositions_by_kind["other_verification"] + state.dispositions_by_kind["deferred"]) > 0
    downstream_checks_required = bool(has_non_flow or state.task_na_labels)
    applicable_set_payload = {
        "task_id": state.task_id,
        "plan_refs": state.sorted_plan_refs,
        "binding_refs": state.sorted_binding_refs,
        "source_refs": state.sorted_source_refs,
        "resolved_definitions": state.sorted_resolved_definitions,
        "dispositions": state.sorted_dispositions,
    }
    applicable_set_digest = _owner.codec.canonical_digest(applicable_set_payload)

    return {
        "plan_refs": state.sorted_plan_refs,
        "binding_refs": state.sorted_binding_refs,
        "source_refs": state.sorted_source_refs,
        "resolved_definitions": state.sorted_resolved_definitions,
        "dispositions": state.sorted_dispositions,
        "applicable_flow_closure": state.applicable_flow_closure,
        "applicable_requirements": sorted(state.applicable_req_ids),
        "applicable_obligations": sorted(
            state.seen_obligations.values(),
            key=lambda r: (r["plan_id"], r["binding_revision"], r["id"]),
        ),
        "applicable_implementation_objects": sorted(
            state.seen_impl_objects.values(),
            key=lambda r: (r["plan_id"], r["binding_revision"], r["id"]),
        ),
        "applicable_scope_ids": sorted(state.owning_scope_ids),
        "applicable_set_digest": applicable_set_digest,
        "non_flow_summary": {
            "has_non_flow_dispositions": has_non_flow,
            "dispositions_by_kind": state.dispositions_by_kind,
            "free_label_exemption_allowed": False,
            "detected_non_authoritative_labels": list(state.task_na_labels),
            "downstream_definition_check_required": downstream_checks_required,
            "downstream_impact_check_required": downstream_checks_required,
        },
        "non_overlapping_unapplied_operations": state.non_overlapping_ops,
    }
