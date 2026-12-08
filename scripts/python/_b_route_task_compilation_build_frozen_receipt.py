"""Task compilation build frozen receipt."""

from __future__ import annotations

from _b_route_task_compilation_build_state import CompilationBuildState


def _freeze_compiled_task_operation(_owner, state: CompilationBuildState) -> None:
    state.frozen = {
        "producer": _owner.PRODUCER,
        "request": _owner.deepcopy(state.request),
        "allocations": state.proposed_allocations,
        "scope_ids": state.scope_ids,
        "authority_refs": state.authority_refs,
        "targets": state.targets,
        "compilation": {
            "plan_id": state.plan_id,
            "scope_id": state.scope_id,
            "preview_digest": state.preview_doc["preview_digest"],
            "current_catalog_digest": _owner.codec.raw_digest(state.catalog_raw),
            "current_frame_digest": _owner.codec.canonical_digest(state.bundle.semantic_frame),
            "plan_ref": _owner.deepcopy(state.plan_ref),
            "old_scope_ids": state.old_scope_ids,
            "new_scope_ids": state.new_scope_ids,
            "triplet_before_projections": state.triplet_before_proj,
            "triplet_after_projections": state.triplet_after_proj,
        },
    }
    _owner.journal._operation_schema(state.frozen, "Frozen")


def _verify_proposed_compilation_receipt(_owner, state: CompilationBuildState) -> None:
    candidates = {row["path"]: _owner.projection.serialized(row["after_payload"]) for row in state.targets}
    candidates[_owner.records.CATALOG_PATH] = state.catalog_raw
    compiled_join = _owner.records.TaskJoinContext(
        master=state.compiled_master, back=state.compiled_back, gameplay=state.compiled_gameplay
    )
    draft_bundle = _owner.records._Bundle(candidates, state.root, _owner.records.CATALOG_PATH, None, compiled_join)
    owners = {(row["kind"], row["definition_id"]): row for row in state.catalog["definition_owners"]}
    pre_receipt = _owner.projection.receipt_for_frozen(
        operation_id=state.operation_id, frozen=state.frozen, resolved_definitions=[], catalog_before=state.catalog_raw
    )
    resolved = draft_bundle.closure(
        pre_receipt["plan_refs"], pre_receipt["binding_refs"], owners, _owner.records.BASE + f"commits/{state.operation_id}.json"
    )
    full_receipt = _owner.projection.receipt_for_frozen(
        operation_id=state.operation_id,
        frozen=state.frozen,
        resolved_definitions=[resolved[k] for k in sorted(resolved)],
        catalog_before=state.catalog_raw,
    )
    _owner.projection.catalog_for_receipt(
        current_catalog=state.catalog_raw,
        receipt=full_receipt,
        candidates=candidates,
        task_join=compiled_join,
        root=state.root,
        frozen=state.frozen,
    )
