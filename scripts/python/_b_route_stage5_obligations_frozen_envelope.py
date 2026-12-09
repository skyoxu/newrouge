"""Stage5 obligations frozen envelope."""

from __future__ import annotations


def _build_frozen_envelope(
    _owner, authority_refs, bundle, catalog_raw, new_scope_ids, old_scope_ids, plan_id, plan_ref,
    prior_binding_ref, proposed_allocations, request, scope_id, scope_ids, sync_entries, targets,
    task_input_set_digests,
):
    frozen = {
        "producer": _owner.PRODUCER,
        "request": _owner.deepcopy(request),
        "allocations": proposed_allocations,
        "scope_ids": scope_ids,
        "authority_refs": authority_refs,
        "targets": targets,
        "binding_meta": {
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
            "task_input_set_digests": task_input_set_digests,
        },
    }
    _owner.journal._operation_schema(frozen, "Frozen", schema_id=_owner.OPERATION_SCHEMA)
    return frozen


def _collect_frozen_authorities(
    _owner, catalog, catalog_raw, pre_sync_overrides, public_sync_path_set, root, scope_id,
    scope_ids, snapshot, stage5_binding, sync_entries, targets, triplet, updated_origins,
):
    excluded_auth = {row["path"] for row in targets} | public_sync_path_set
    carried_log_digests: dict[str, str] = {}
    for target_doc in (stage5_binding, updated_origins):
        for child in _owner.records._walk(target_doc):
            if set(child) == {"owner", "ref", "files"}:
                for item in child["files"]:
                    rel = item["path"]
                    if rel in excluded_auth:
                        continue
                    if rel.startswith("logs/"):
                        raw_log = snapshot.read(rel, optional=True)
                        if raw_log is not None:
                            _owner._require(
                                _owner.codec.raw_digest(raw_log) == item["raw_digest"],
                                item["raw_digest"],
                                rel,
                                _owner.codec.ReasonCode.INPUT_STALE,
                                resume_ref=rel,
                                return_stage="5",
                            )
                        carried_log_digests[rel] = item["raw_digest"]
                    else:
                        raw_item = snapshot.read(rel)
                        _owner._require(
                            _owner.codec.raw_digest(raw_item) == item["raw_digest"],
                            item["raw_digest"],
                            rel,
                            _owner.codec.ReasonCode.INPUT_STALE,
                            resume_ref=rel,
                            return_stage="5",
                        )
    for head in catalog.get("scope_heads", []):
        if head.get("scope_id") in set(scope_ids):
            rref = head.get("receipt_ref")
            if type(rref) is dict and type(rref.get("path")) is str:
                snapshot.read(rref["path"])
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
    return authority_refs, bundle


def _validate_draft_publication(_owner, catalog, catalog_raw, frozen, operation_id, root, targets, triplet, virtual_files):
    candidates: dict[str, bytes] = {
        row["path"]: _owner.projection.serialized(row["after_payload"]) for row in targets
    }
    candidates[_owner.records.CATALOG_PATH] = catalog_raw
    for rel, raw in virtual_files.items():
        candidates[rel] = raw

    draft_bundle = _owner.records._Bundle(candidates, root, _owner.records.CATALOG_PATH, None, triplet["join"])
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
        task_join=triplet["join"],
        root=root,
        frozen=frozen,
    )
