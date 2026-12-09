"""Chapter4 binding build frozen."""

from __future__ import annotations


def _resolve_stage4_scopes(
    _owner,
    scope_id,
    affected_existing_heads,
    targets,
    public_sync_path_set,
    plan_id,
    plan,
    conserved_task_ids,
):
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
    return old_scope_ids, new_scope_ids, scope_ids


def _collect_frozen_authority_refs(_owner, targets, public_sync_path_set, snapshot, carried_log_digests, sync_entries):
    excluded_auth = {row["path"] for row in targets} | public_sync_path_set
    authority_map: dict[str, str] = {
        name: digest
        for name, digest in snapshot.files.items()
        if digest is not None and name not in excluded_auth
    }
    for log_rel, log_dg in carried_log_digests.items():
        if log_rel not in excluded_auth:
            authority_map[log_rel] = log_dg
    for entry in sync_entries:
        authority_map[entry["path"]] = entry["after_sha256"]
    authority_refs = [
        {"path": name, "schema_version": "raw.bytes.v1", "raw_digest": digest}
        for name, digest in sorted(authority_map.items())
    ]
    return authority_refs


def _freeze_stage4_operation(
    _owner,
    root,
    catalog_raw,
    pre_sync_overrides,
    triplet,
    scope_id,
    request,
    proposed_allocations,
    scope_ids,
    authority_refs,
    targets,
    plan_id,
    prior_binding_ref,
    plan_ref,
    old_scope_ids,
    new_scope_ids,
    sync_entries,
    chapter7_required,
    triplet_before_proj,
    triplet_after_proj,
):
    bundle_candidates: dict[str, bytes] = {_owner.records.CATALOG_PATH: catalog_raw}
    if pre_sync_overrides:
        bundle_candidates.update(pre_sync_overrides)
    bundle = _owner.records._PublishedBundle(
        bundle_candidates, root, _owner.records.CATALOG_PATH, None, triplet["join"]
    )
    loaded_cat = bundle.load(_owner.records.CATALOG_PATH)
    bundle.select(loaded_cat, [scope_id])
    bundle.expand()
    bundle.relationships(loaded_cat)
    bundle.bytes.stable()

    frozen = {
        "producer": _owner.PRODUCER,
        "request": _owner.deepcopy(request),
        "allocations": proposed_allocations,
        "scope_ids": scope_ids,
        "authority_refs": authority_refs,
        "targets": targets,
        "refinement": {
            "plan_id": plan_id,
            "scope_id": scope_id,
            "prior_binding_ref": _owner.deepcopy(prior_binding_ref),
            "plan_ref": _owner.deepcopy(plan_ref),
            "current_catalog_digest": _owner.codec.raw_digest(catalog_raw),
            "current_frame_digest": _owner.codec.canonical_digest(bundle.semantic_frame),
            "old_scope_ids": old_scope_ids,
            "new_scope_ids": new_scope_ids,
            "has_public_changes": bool(sync_entries),
            "public_sync_entries": sync_entries,
            "chapter7_required": chapter7_required,
            "triplet_before_projections": triplet_before_proj,
            "triplet_after_projections": triplet_after_proj,
        },
    }
    _owner.journal._operation_schema(frozen, "Frozen")
    return frozen


def _verify_prospective_stage4_bundle(
    _owner,
    root,
    targets,
    catalog_raw,
    virtual_files,
    compiled_join,
    catalog,
    operation_id,
    frozen,
):
    candidates: dict[str, bytes] = {
        row["path"]: _owner.projection.serialized(row["after_payload"]) for row in targets
    }
    candidates[_owner.records.CATALOG_PATH] = catalog_raw
    for rel, raw in virtual_files.items():
        candidates[rel] = raw

    draft_bundle = _owner.records._Bundle(candidates, root, _owner.records.CATALOG_PATH, None, compiled_join)
    owners = {(row["kind"], row["definition_id"]): row for row in catalog["definition_owners"]}
    pre_receipt = _owner.projection.receipt_for_frozen(
        operation_id=operation_id, frozen=frozen, resolved_definitions=[], catalog_before=catalog_raw
    )
    resolved = draft_bundle.closure(
        pre_receipt["plan_refs"],
        pre_receipt["binding_refs"],
        owners,
        _owner.records.BASE + f"commits/{operation_id}.json",
    )
    full_receipt = _owner.projection.receipt_for_frozen(
        operation_id=operation_id,
        frozen=frozen,
        resolved_definitions=[resolved[k] for k in sorted(resolved)],
        catalog_before=catalog_raw,
    )
    _owner.projection.catalog_for_receipt(
        current_catalog=catalog_raw,
        receipt=full_receipt,
        candidates=candidates,
        task_join=compiled_join,
        root=root,
        frozen=frozen,
    )
