"""Task resolver task origin governed route."""

from __future__ import annotations

from typing import Any


def _collect_and_verify_task_origin_reverse_bindings(_owner, state):
    seen_bindings: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for head in state.catalog["scope_heads"]:
        for bref in head["binding_refs"]:
            bkey = _owner.codec.canonical_digest(bref)
            if bkey not in seen_bindings:
                bdoc = _owner._load_formal_json(state.observations, bref)
                seen_bindings[bkey] = (bref, bdoc)

    state.active_bindings_for_task: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for bref, bdoc in seen_bindings.values():
        for mapping in bdoc["task_mappings"]:
            if mapping["task_id"] == state.validated_tid:
                state.active_bindings_for_task.append((bref, bdoc, mapping))

    state.origins_row = state.origins_by_tid.get(state.validated_tid)
    state.catalog_row = state.catalog_by_tid.get(state.validated_tid)

    any_b_entry = (state.origins_row is not None) or (state.catalog_row is not None) or bool(state.active_bindings_for_task)
    state.all_b_entries = (state.origins_row is not None) and (state.catalog_row is not None) and bool(state.active_bindings_for_task)

    if any_b_entry and not state.all_b_entries:
        state.result["route_required"] = "B"
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.validated_tid),
            expected="three-way reverse consistency across origins.tasks, catalog.task_index, and active bindings",
            actual={
                "in_origins": state.origins_row is not None,
                "in_catalog_task_index": state.catalog_row is not None,
                "active_binding_count": len(state.active_bindings_for_task),
            },
            resume_ref=_owner.ORIGINS_PATH,
        )


def _resolve_committed_task_origin_route(_owner, state):
    if state.all_b_entries:
        state.result["route_required"] = "B"
        b_resolved = _owner._resolve_b_applicable_set(
            observations=state.observations,
            catalog=state.catalog,
            origins=state.origins,
            task_id=state.validated_tid,
            origins_row=state.origins_row,
            catalog_row=state.catalog_row,
            active_bindings=state.active_bindings_for_task,
            task_na_labels=state.task_na_labels,
            unapplied_ops=state.unapplied_ops,
        )
        state.result["route"] = "B"
        state.result["route_required"] = "B"
        state.result["plan_refs"] = b_resolved["plan_refs"]
        state.result["binding_refs"] = b_resolved["binding_refs"]
        state.result["source_refs"] = b_resolved["source_refs"]
        state.result["resolved_definitions"] = b_resolved["resolved_definitions"]
        state.result["dispositions"] = b_resolved["dispositions"]
        state.result["applicable_flow_closure"] = b_resolved["applicable_flow_closure"]
        state.result["applicable_requirements"] = b_resolved["applicable_requirements"]
        state.result["applicable_obligations"] = b_resolved["applicable_obligations"]
        state.result["applicable_implementation_objects"] = b_resolved["applicable_implementation_objects"]
        state.result["applicable_scope_ids"] = b_resolved["applicable_scope_ids"]
        _owner._publish_task_applicable_set_digest(state.result, b_resolved)
        state.result["non_flow_summary"] = b_resolved["non_flow_summary"]
        state.result["pending_summary"]["non_overlapping_unapplied_operations"] = b_resolved[
            "non_overlapping_unapplied_operations"
        ]
        state.result["ok"] = True
    else:
        try:
            a_resolved = _owner._resolve_frozen_a_candidate(
                root=state.root_path,
                observations=state.observations,
                policy=state.policy,
                origins=state.origins,
                task_id=state.validated_tid,
                operation=state.validated_op,
                live_task_def_digest=state.live_task_def_digest,
                task_b_traces=state.task_b_traces,
                task_na_labels=state.task_na_labels,
                unapplied_ops=state.unapplied_ops,
            )
        except _owner.codec.CodecError:
            state.result["route_required"] = "B"
            raise
        state.result["route"] = "A"
        state.result["route_required"] = "A"
        state.result["frozen_a_boundary"] = a_resolved["frozen_a_boundary"]
        state.result["pending_summary"]["non_overlapping_unapplied_operations"] = a_resolved[
            "non_overlapping_unapplied_operations"
        ]
        state.result["ok"] = True
