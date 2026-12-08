"""Chapter4 binding build records."""

from __future__ import annotations

from typing import Any


def _next_stage4_revision(_owner, root, inventory_ops, prior_binding, operation_id, plan_id, allocations):
    inv = inventory_ops if inventory_ops is not None else _owner.journal.operation_inventory(root)
    existing_revs = [prior_binding["binding_revision"]]
    for op in inv:
        if op["operation_id"] == operation_id:
            continue
        claim = op["frozen"]["allocations"]
        if claim.get("plan_id") == plan_id and claim.get("binding_revision") is not None:
            existing_revs.append(claim["binding_revision"])
    binding_revision = (
        allocations["binding_revision"]
        if allocations is not None
        else max(existing_revs) + 1
    )
    _owner._require(
        binding_revision > prior_binding["binding_revision"],
        "strictly monotonic binding_revision",
        binding_revision,
        _owner.codec.ReasonCode.REVISION_MISMATCH,
        entity_id=plan_id,
        return_stage="4",
    )
    return binding_revision


def _serialize_stage4_records(
    _owner,
    root,
    request,
    plan,
    plan_id,
    plan_ref,
    prior_binding,
    catalog,
    binding_revision,
    virtual_files,
    event_types_map,
    current_origins,
    conserved_task_ids,
):
    stage4_binding, chapter7_required = _owner._build_stage4_binding(
        root=root,
        request=request,
        plan=plan,
        plan_ref=plan_ref,
        prior_binding=prior_binding,
        catalog=catalog,
        binding_revision=binding_revision,
        virtual_files=virtual_files,
        event_types_map=event_types_map,
    )
    binding_path = f"{_owner.records.BASE}bindings/{plan_id}/{binding_revision}.json"
    b_check = _owner.records.validate_record(stage4_binding, path=binding_path)
    if not b_check.ok:
        raise _owner.codec.CodecError(b_check.diagnostic)
    binding_raw = _owner.projection.serialized(stage4_binding)
    binding_ref = _owner.projection.reference(binding_path, binding_raw)

    # 7. Update task-origins.v1.json preserving ALL other plans' refs on shared Tasks.
    updated_origins = _owner._build_updated_origins(
        current_origins=current_origins,
        plan_id=plan_id,
        plan_ref=plan_ref,
        binding_ref=binding_ref,
        conserved_task_ids=conserved_task_ids,
    )
    origins_path = _owner.records.BASE + "task-origins.v1.json"
    origins_after_raw = _owner.projection.serialized(updated_origins)
    return stage4_binding, chapter7_required, binding_path, binding_raw, updated_origins, origins_path, origins_after_raw


def _pin_stage4_authorities(_owner, snapshot, public_sync_path_set, plan, stage4_binding, updated_origins):
    carried_log_digests: dict[str, str] = {}
    _owner._collect_plan_authority_files(snapshot, plan, exclude=public_sync_path_set)
    _owner._collect_plan_authority_files(
        snapshot, stage4_binding, exclude=public_sync_path_set, carried_log_digests=carried_log_digests
    )
    _owner._collect_plan_authority_files(
        snapshot, updated_origins, exclude=public_sync_path_set, carried_log_digests=carried_log_digests
    )
    return carried_log_digests


def _build_updated_origins(
    _owner,
    *,
    current_origins: dict[str, Any],
    plan_id: str,
    plan_ref: dict[str, Any],
    binding_ref: dict[str, Any],
    conserved_task_ids: list[int],
) -> dict[str, Any]:
    """Update task-origins.v1.json for plan_id while strictly preserving ALL other plans' refs on shared Tasks."""
    origins_by_tid = {row["task_id"]: _owner.deepcopy(row) for row in current_origins["tasks"]}
    for tid in conserved_task_ids:
        _owner._require(
            tid in origins_by_tid,
            f"existing task-origins.v1.json entry for B-route Task {tid}",
            tid,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=str(tid),
            resume_ref=_owner.records.BASE + "task-origins.v1.json",
            return_stage="3C",
        )
        row = origins_by_tid[tid]
        # Preserve EVERY other plan's plan_refs and binding_refs verbatim; replace only plan_id's binding_ref.
        other_plans = [p for p in row["plan_refs"] if p["entity_id"] != plan_id]
        other_bindings = [b for b in row["binding_refs"] if b["entity_id"] != plan_id]
        row["plan_refs"] = other_plans + [_owner.deepcopy(plan_ref)]
        row["binding_refs"] = other_bindings + [_owner.deepcopy(binding_ref)]

    updated = {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": int(current_origins["revision"]) + 1,
        "tasks": [origins_by_tid[tid] for tid in sorted(origins_by_tid)],
        "frozen_legacy_refs": _owner.deepcopy(current_origins.get("frozen_legacy_refs", [])),
    }
    origins_path = _owner.records.BASE + "task-origins.v1.json"
    checked = _owner.records.validate_record(updated, path=origins_path)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    return updated


def _collect_plan_authority_files(
    _owner,
    snapshot: Chapter4Snapshot,
    doc: dict[str, Any],
    *,
    exclude: set[str],
    carried_log_digests: dict[str, str] | None,
) -> None:
    for child in _owner.records._walk(doc):
        if set(child) == {"owner", "ref", "files"}:
            for item in child["files"]:
                rel = item["path"]
                if rel in exclude:
                    continue
                if rel.startswith("logs/"):
                    if carried_log_digests is not None:
                        raw_log = snapshot.read(rel, optional=True)
                        if raw_log is not None:
                            _owner._require(
                                _owner.codec.raw_digest(raw_log) == item["raw_digest"],
                                item["raw_digest"],
                                rel,
                                _owner.codec.ReasonCode.INPUT_STALE,
                                resume_ref=rel,
                                return_stage="4",
                            )
                        carried_log_digests[rel] = item["raw_digest"]
                    continue
                raw = snapshot.read(rel)
                _owner._require(
                    _owner.codec.raw_digest(raw) == item["raw_digest"],
                    item["raw_digest"],
                    rel,
                    _owner.codec.ReasonCode.INPUT_STALE,
                    resume_ref=rel,
                    return_stage="4",
                )
