"""Stage5 obligations binding targets."""

from __future__ import annotations


def _stage_binding_targets(
    _owner, binding_path, conserved_set, origins, origins_raw, plan_id, stage5_binding,
    stage5_binding_raw,
):
    new_binding_ref = _owner.projection.reference(binding_path, stage5_binding_raw)
    updated_origins = _owner.deepcopy(origins)
    updated_origins["revision"] = origins["revision"] + 1
    for row in updated_origins["tasks"]:
        if row["task_id"] not in conserved_set:
            continue
        kept_bindings = [ref for ref in row["binding_refs"] if ref["entity_id"] != plan_id]
        kept_bindings.append(_owner.deepcopy(new_binding_ref))
        kept_bindings.sort(key=lambda r: (r["entity_id"], r["revision"], r["path"]))
        row["binding_refs"] = kept_bindings
    updated_origins_raw = _owner.projection.serialized(updated_origins)
    o_checked = _owner.records.validate_record(updated_origins_raw, path=_owner.records.BASE + "task-origins.v1.json")
    if not o_checked.ok:
        raise _owner.codec.CodecError(o_checked.diagnostic)

    # 16. Build targets, allocations, scope_ids, authority_refs, and frozen payload.
    targets = [
        {
            "path": binding_path,
            "schema_version": "newrouge.b-route-binding.v1",
            "before_raw_digest": None,
            "after_payload": stage5_binding,
            "after_raw_digest": _owner.codec.raw_digest(stage5_binding_raw),
            "verification_mode": "immutable_bytes",
        },
        {
            "path": _owner.records.BASE + "task-origins.v1.json",
            "schema_version": "newrouge.b-route-origins.v1",
            "before_raw_digest": _owner.codec.raw_digest(origins_raw),
            "after_payload": updated_origins,
            "after_raw_digest": _owner.codec.raw_digest(updated_origins_raw),
            "verification_mode": "immutable_bytes",
        },
    ]
    return targets, updated_origins


def _resolve_binding_scope_ids(
    _owner, allocations, binding_revision, catalog, conserved_task_ids, operation_id, plan,
    plan_id, public_sync_path_set, scope_id, targets, triplet, updated_origins,
):
    task_definitions = {
        str(tid): _owner.codec.canonical_digest(_owner.protection.task_definition_projection(triplet["master"][tid]))
        for tid in conserved_task_ids
    }
    proposed_allocations = {
        "plan_id": plan_id,
        "plan_revision": plan["revision"],
        "binding_revision": binding_revision,
        "origins_revision": updated_origins["revision"],
        "task_definitions": task_definitions,
    }
    _owner._require(
        allocations is None or allocations == proposed_allocations,
        "unchanged frozen stage5_obligations allocations",
        proposed_allocations,
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
    )

    affected_existing_heads = [
        head
        for head in catalog["scope_heads"]
        if any(ref["entity_id"] == plan_id for ref in head["plan_refs"] + head["binding_refs"])
    ]
    old_scope_ids = sorted({scope_id} | {head["scope_id"] for head in affected_existing_heads})
    new_scope_ids = list(
        _owner.op_scope.resource_scopes(
            target_paths=[row["path"] for row in targets] + sorted(public_sync_path_set),
            plan_ids=[plan_id],
            requirement_ids=[row["requirement_id"] for row in plan["requirements"]],
            flow_ids=[row["id"] for row in plan["definitions"]["flows"]],
            command_ids=[row["id"] for row in plan["definitions"]["commands"]],
            state_ids=[row["id"] for row in plan["definitions"]["states"]],
            task_ids=conserved_task_ids,
        )
    )
    scope_ids = sorted(set(old_scope_ids) | set(new_scope_ids))
    return new_scope_ids, old_scope_ids, proposed_allocations, scope_ids
