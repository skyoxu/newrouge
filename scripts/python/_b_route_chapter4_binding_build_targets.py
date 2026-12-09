"""Chapter4 binding build targets."""

from __future__ import annotations

from typing import Any


def _immutable_stage4_targets(
    _owner,
    root,
    allocations,
    binding_path,
    stage4_binding,
    binding_raw,
    origins_path,
    origins_raw,
    updated_origins,
    origins_after_raw,
):
    if allocations is None:
        _owner._require(
            _owner._read_bytes(root, binding_path, optional=True) is None,
            "fresh immutable stage=4 binding path",
            binding_path,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=binding_path,
            return_stage="4",
        )

    targets: list[dict[str, Any]] = [
        {
            "path": binding_path,
            "schema_version": "newrouge.b-route-binding.v1",
            "before_raw_digest": None,
            "after_payload": stage4_binding,
            "after_raw_digest": _owner.codec.raw_digest(binding_raw),
            "verification_mode": "immutable_bytes",
        },
        {
            "path": origins_path,
            "schema_version": "newrouge.b-route-origins.v1",
            "before_raw_digest": _owner.codec.raw_digest(origins_raw),
            "after_payload": updated_origins,
            "after_raw_digest": _owner.codec.raw_digest(origins_after_raw),
            "verification_mode": "immutable_bytes",
        },
    ]
    return targets


def _append_triplet_projection_targets(
    _owner,
    root,
    targets,
    triplet,
    triplet_sync_reqs,
    event_types_map,
    conserved_task_ids,
    binding_path,
    virtual_files,
):
    triplet_before_proj: dict[str, str] | None = None
    triplet_after_proj: dict[str, str] | None = None
    compiled_join = triplet["join"]
    if triplet_sync_reqs:
        allowed_events = set(event_types_map.values())
        synced_master, synced_back, synced_gameplay = _owner._apply_triplet_ref_sync(
            root=root,
            triplet=triplet,
            sync_entries=triplet_sync_reqs,
            allowed_task_ids=set(conserved_task_ids),
            allowed_events=allowed_events,
            binding_path=binding_path,
            virtual_files=virtual_files,
        )
        compiled_join = _owner.records.TaskJoinContext(
            master=synced_master, back=synced_back, gameplay=synced_gameplay
        )
        triplet_before_proj = {}
        triplet_after_proj = {}
        for key, payload in (("master", synced_master), ("back", synced_back), ("gameplay", synced_gameplay)):
            tpath = _owner.TRIPLET[key]
            before_raw = triplet["raws"][key]
            after_raw = _owner.projection.serialized(payload)
            b_proj = _owner.records.task_document_digest(tpath, before_raw)
            a_proj = _owner.records.task_document_digest(tpath, after_raw)
            triplet_before_proj[tpath] = b_proj
            triplet_after_proj[tpath] = a_proj
            targets.append(
                {
                    "path": tpath,
                    "schema_version": _owner.TRIPLET_SCHEMAS[tpath],
                    "before_raw_digest": _owner.codec.raw_digest(before_raw),
                    "after_payload": payload,
                    "after_raw_digest": _owner.codec.raw_digest(after_raw),
                    "verification_mode": "task_definition_projection",
                    "codec_version": _owner.records.PROJECTION_CODEC,
                    "before_projection_digest": b_proj,
                    "after_projection_digest": a_proj,
                }
            )
    return compiled_join, triplet_before_proj, triplet_after_proj


def _freeze_stage4_allocations(
    _owner,
    triplet,
    conserved_task_ids,
    plan_id,
    plan,
    binding_revision,
    updated_origins,
    operation_id,
    allocations,
):
    task_definitions: dict[str, str] = {}
    for tid in conserved_task_ids:
        defn = {
            "master": _owner.protection.task_definition_projection(triplet["master"][tid]),
            "back": [
                _owner.protection.task_definition_projection(row)
                for row in triplet["docs"]["back"]
                if row["taskmaster_id"] == tid
            ],
            "gameplay": [
                _owner.protection.task_definition_projection(row)
                for row in triplet["docs"]["gameplay"]
                if row["taskmaster_id"] == tid
            ],
        }
        task_definitions[str(tid)] = _owner.codec.canonical_digest(defn)

    proposed_allocations = {
        "plan_id": plan_id,
        "plan_revision": plan["revision"],
        "binding_revision": binding_revision,
        "origins_revision": updated_origins["revision"],
        "task_definitions": task_definitions,
    }
    _owner._require(
        allocations is None or allocations == proposed_allocations,
        "unchanged frozen chapter4_binding allocations",
        proposed_allocations,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )
    return proposed_allocations
