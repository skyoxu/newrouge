"""Task compilation build targets."""

from __future__ import annotations

from _b_route_task_compilation_build_state import CompilationBuildState
from typing import Any


def _project_compilation_targets(_owner, state: CompilationBuildState) -> None:
    _owner._check_chapter3_task_scope(
        state.root, view_deltas=state.preview_doc["view_deltas"], allocations=state.proposed_allocations, snapshot=state.snapshot
    )

    # 10. Assemble immutable_bytes targets (binding, origins) and task_definition_projection targets (triplet).
    binding_raw = _owner.projection.serialized(state.compiled_binding)
    origins_after_raw = _owner.projection.serialized(state.compiled_origins)
    origins_path = _owner.records.BASE + "task-origins.v1.json"
    if state.allocations is None:
        _owner._require(
            _owner._read_bytes(state.root, state.binding_path, optional=True) is None,
            "fresh immutable binding revision path",
            state.binding_path,
            _owner.codec.ReasonCode.CONFLICT,
        )

    state.targets: list[dict[str, Any]] = [
        {
            "path": state.binding_path,
            "schema_version": "newrouge.b-route-binding.v1",
            "before_raw_digest": None,
            "after_payload": state.compiled_binding,
            "after_raw_digest": _owner.codec.raw_digest(binding_raw),
            "verification_mode": "immutable_bytes",
        },
        {
            "path": origins_path,
            "schema_version": "newrouge.b-route-origins.v1",
            "before_raw_digest": _owner.codec.raw_digest(state.origins_raw),
            "after_payload": state.compiled_origins,
            "after_raw_digest": _owner.codec.raw_digest(origins_after_raw),
            "verification_mode": "immutable_bytes",
        },
    ]

    state.triplet_before_proj: dict[str, str] = {}
    state.triplet_after_proj: dict[str, str] = {}
    for key, payload in (("master", state.compiled_master), ("back", state.compiled_back), ("gameplay", state.compiled_gameplay)):
        tpath = _owner.TRIPLET[key]
        before_raw = state.triplet["raws"][key]
        after_raw = _owner.projection.serialized(payload)
        b_proj = _owner.records.task_document_digest(tpath, before_raw)
        a_proj = _owner.records.task_document_digest(tpath, after_raw)
        state.triplet_before_proj[tpath] = b_proj
        state.triplet_after_proj[tpath] = a_proj
        state.targets.append({
            "path": tpath,
            "schema_version": _owner.TRIPLET_SCHEMAS[tpath],
            "before_raw_digest": _owner.codec.raw_digest(before_raw),
            "after_payload": payload,
            "after_raw_digest": _owner.codec.raw_digest(after_raw),
            "verification_mode": "task_definition_projection",
            "codec_version": _owner.records.PROJECTION_CODEC,
            "before_projection_digest": b_proj,
            "after_projection_digest": a_proj,
        })


def _verify_published_compilation_scope(_owner, state: CompilationBuildState) -> None:
    state.old_scope_ids = sorted({state.scope_id} | {head["scope_id"] for head in state.affected_existing_heads})
    state.new_scope_ids = list(
        _owner.op_scope.resource_scopes(
            target_paths=[row["path"] for row in state.targets],
            plan_ids=[state.plan_id],
            requirement_ids=[row["requirement_id"] for row in state.plan["requirements"]],
            flow_ids=[row["id"] for row in state.plan["definitions"]["flows"]],
            command_ids=[row["id"] for row in state.plan["definitions"]["commands"]],
            state_ids=[row["id"] for row in state.plan["definitions"]["states"]],
            task_ids=sorted(state.affected_tids),
        )
    )
    state.scope_ids = sorted(set(state.old_scope_ids) | set(state.new_scope_ids))

    # 12. Build authority_refs (strictly excluding all target paths).
    target_set = {row["path"] for row in state.targets}
    state.authority_refs = [
        {"path": name, "schema_version": "raw.bytes.v1", "raw_digest": digest}
        for name, digest in sorted(state.snapshot.files.items())
        if digest is not None and name not in target_set
    ]

    # Compute current affected semantic frame digest using _PublishedBundle.
    state.bundle = _owner.records._PublishedBundle(
        {_owner.records.CATALOG_PATH: state.catalog_raw}, state.root, _owner.records.CATALOG_PATH, None, state.triplet["join"]
    )
    loaded_cat = state.bundle.load(_owner.records.CATALOG_PATH)
    state.bundle.select(loaded_cat, [state.catalog_scope_id])
    state.bundle.expand()
    state.bundle.relationships(loaded_cat)
    state.bundle.bytes.stable()
