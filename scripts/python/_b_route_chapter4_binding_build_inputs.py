"""Chapter4 binding build inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_stage4_published_records(_owner, root, snapshot, committed, plan_id, scope_id):
    _owner._require(
        committed.get("status") == "committed" and committed.get("formal_adoption") is True,
        "committed 3B+3C formal bundle",
        committed.get("status"),
        _owner.codec.ReasonCode.UNPUBLISHED,
        entity_id=plan_id,
        resume_ref=_owner.records.CATALOG_PATH,
        return_stage="3B",
    )
    catalog_raw = snapshot.read(_owner.records.CATALOG_PATH)
    _owner._require(
        _owner.codec.raw_digest(catalog_raw) == committed["catalog_raw_digest"],
        committed["catalog_raw_digest"],
        _owner.codec.raw_digest(catalog_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        resume_ref=_owner.records.CATALOG_PATH,
    )
    catalog = _owner.codec.strict_json_loads(catalog_raw)
    snapshot.read(catalog["policy_ref"]["path"])
    origins_raw = _owner._read_bytes(root, catalog["origins_ref"]["path"])
    current_origins = _owner.codec.strict_json_loads(origins_raw)

    # Locate committed plan_ref and prior 3C/4 binding_ref for plan_id.
    plan_ref = None
    prior_binding_ref = None
    affected_existing_heads: list[dict[str, Any]] = []
    for head in catalog["scope_heads"]:
        head_has_plan = False
        for ref in head["plan_refs"]:
            if ref["entity_id"] == plan_id:
                plan_ref = _owner.deepcopy(ref)
                head_has_plan = True
        for ref in head["binding_refs"]:
            if ref["entity_id"] == plan_id:
                prior_binding_ref = _owner.deepcopy(ref)
                head_has_plan = True
        if head_has_plan or head["scope_id"] == scope_id:
            affected_existing_heads.append(head)

    _owner._require(
        plan_ref is not None,
        f"published 3B plan {plan_id} in catalog",
        plan_id,
        _owner.codec.ReasonCode.UNPUBLISHED,
        entity_id=plan_id,
        resume_ref=_owner.records.CATALOG_PATH,
        return_stage="3B",
    )
    _owner._require(
        prior_binding_ref is not None,
        f"published 3C/4 binding for plan {plan_id} before Chapter 4 refinement",
        plan_id,
        _owner.codec.ReasonCode.UNPUBLISHED,
        entity_id=plan_id,
        resume_ref=_owner.records.CATALOG_PATH,
        return_stage="3C",
    )
    plan = _owner.codec.strict_json_loads(snapshot.read(plan_ref["path"]))
    prior_binding = _owner.codec.strict_json_loads(snapshot.read(prior_binding_ref["path"]))
    _owner._require(
        prior_binding.get("stage") in ("3C", "4", "5"),
        "prior binding stage 3C, 4, or 5",
        prior_binding.get("stage"),
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=plan_id,
        resume_ref=prior_binding_ref["path"],
        return_stage="3C",
    )
    for head in affected_existing_heads:
        snapshot.read(head["receipt_ref"]["path"])
    return catalog, catalog_raw, current_origins, origins_raw, plan, plan_ref, prior_binding, prior_binding_ref, affected_existing_heads


def _load_conserved_stage4_tasks(_owner, snapshot, prior_binding, prior_binding_ref, plan_id):
    triplet = _owner._load_triplet(snapshot)
    conserved_task_ids = sorted(row["task_id"] for row in prior_binding["task_mappings"])
    _owner._require(
        bool(conserved_task_ids),
        "nonempty mapped Task IDs in prior 3C/4 binding",
        plan_id,
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=plan_id,
        resume_ref=prior_binding_ref["path"],
        return_stage="3C",
    )
    return triplet, conserved_task_ids


def _read_committed_stage4(_owner, root, saved_public_sync, scope_id, read_operation_id, _held_scopes):
    pre_sync_overrides = (
        {
            entry["path"]: _owner._decode_b64(entry["before_base64"])
            for entry in saved_public_sync
            if entry.get("before_base64") is not None
        }
        if saved_public_sync
        else None
    ) or None
    # 1. Verify committed bundle via read_committed inside read_operation_context.
    with _owner.commit.read_operation_context(read_operation_id, pre_sync_bytes=pre_sync_overrides):
        committed = _owner.commit.read_committed(
            root, scope_ids=[scope_id], operation_id=read_operation_id, _held_scopes=_held_scopes
        )
    return pre_sync_overrides, committed


def _validate_stage4_build_request(_owner, root, request):
    root = Path(root).resolve()
    _owner.journal.validate_operation_request(request)
    _owner._require(
        request.get("schema_version") == _owner.REQUEST_SCHEMA and request.get("producer") == _owner.PRODUCER,
        _owner.REQUEST_SCHEMA,
        request.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        return_stage="4",
    )
    operation_id = _owner._validate_file_id(request["operation_id"], "operation_id")
    plan_id = _owner._validate_file_id(request["plan_id"], "plan_id")
    scope_id = request["scope_id"]
    _owner.codec.validate_business_id(scope_id)
    _owner.op_scope._legacy_pending(root, None)
    return root, operation_id, plan_id, scope_id


def _load_triplet(_owner, snapshot: Chapter4Snapshot) -> dict[str, Any]:
    raws = {key: snapshot.read(path) for key, path in _owner.TRIPLET.items()}
    docs = {key: _owner.codec.strict_json_loads(raw) for key, raw in raws.items()}
    join = _owner.records.TaskJoinContext(**docs)
    master_by_id, views = join.indexes()
    for task in master_by_id.values():
        _owner.protection._task_state(task, master=True)
    for view_name in ("back", "gameplay"):
        for row in docs[view_name]:
            _owner.protection._task_state(row, master=False)
    return {
        "raws": raws,
        "docs": docs,
        "join": join,
        "master": master_by_id,
        "views": views,
    }
