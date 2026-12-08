"""Task preview preview origins."""

from __future__ import annotations

from typing import Any


def _merge_preview_origin_rows(
    _owner, source_refs, origins_by_tid, removed_existing_tids, mapped_existing_tids, plan_id,
    plan_ref, existing_map, candidate_map, preview_binding_ref,
):
    for tid in sorted(removed_existing_tids - mapped_existing_tids):
        existing_row = origins_by_tid.get(tid)
        if existing_row is None:
            continue
        remaining_plans = [
            p for p in existing_row.get("plan_refs", [])
            if p.get("entity_id") != plan_id and p.get("path") != plan_ref["path"]
        ]
        remaining_bindings = [
            b for b in existing_row.get("binding_refs", [])
            if b.get("entity_id") != plan_id
        ]
        if not remaining_plans:
            del origins_by_tid[tid]
        else:
            existing_row["plan_refs"] = remaining_plans
            existing_row["binding_refs"] = remaining_bindings

    for tid in sorted(existing_map):
        existing_row = origins_by_tid.get(tid)
        if existing_row is None:
            origins_by_tid[tid] = {
                "task_id": tid,
                "source_refs": _owner.copy.deepcopy(source_refs),
                "plan_refs": [_owner.copy.deepcopy(plan_ref)],
                "binding_refs": [_owner.copy.deepcopy(preview_binding_ref)],
            }
        else:
            existing_row["source_refs"] = _owner._dedupe_owned_refs(existing_row["source_refs"] + source_refs)
            existing_row["plan_refs"] = [
                p for p in existing_row["plan_refs"] if p.get("entity_id") != plan_id
            ] + [_owner.copy.deepcopy(plan_ref)]
            existing_row["binding_refs"] = [
                b for b in existing_row["binding_refs"] if b.get("entity_id") != plan_id
            ] + [_owner.copy.deepcopy(preview_binding_ref)]

    origin_tasks: list[dict[str, Any]] = [origins_by_tid[tid] for tid in sorted(origins_by_tid)]
    for ckey in sorted(candidate_map):
        origin_tasks.append(
            {
                "task_id": None,
                "candidate_key": ckey,
                "source_refs": _owner.copy.deepcopy(source_refs),
                "plan_refs": [_owner.copy.deepcopy(plan_ref)],
                "binding_refs": [_owner.copy.deepcopy(preview_binding_ref)],
            }
        )
    return origin_tasks


def _verify_preview_origins_schema(
    _owner, origins_preview, origin_tasks, has_pending_candidates, schema_compat, plan_id,
    plan_ref,
):
    origins_path = _owner.records.BASE + "task-origins.v1.json"
    if not has_pending_candidates:
        origins_check = _owner.records.validate_record(origins_preview, path=origins_path)
    else:
        scratch_origins = _owner.copy.deepcopy(origins_preview)
        next_tid = max([row["task_id"] for row in origin_tasks if row["task_id"] is not None] or [0]) + 100000
        for row in scratch_origins["tasks"]:
            if row["task_id"] is None:
                row.pop("candidate_key", None)
                row["task_id"] = next_tid
                next_tid += 1
        origins_check = _owner.records.validate_record(scratch_origins, path=origins_path)
    schema_compat["origins_isomorphic_valid"] = origins_check.ok
    schema_compat["origins_validation_diagnostic"] = (
        None if origins_check.ok else origins_check.diagnostic.to_dict()
    )
    if not origins_check.ok:
        _owner._fail(
            origins_check.diagnostic.reason_code,
            owning_stage="3C",
            stage=origins_check.diagnostic.stage or _owner.codec.Stage.SCHEMA,
            entity_id=plan_id,
            expected="origins_preview isomorphic to newrouge.b-route-origins.v1",
            actual=origins_check.diagnostic.to_dict(),
            resume_ref=plan_ref["path"],
            path=origins_path,
        )


def _project_preview_task_origins(
    _owner, binding_path, plan_id, binding_revision, binding_preview, plan, origins,
    removed_existing_tids, mapped_existing_tids, plan_ref, existing_map, candidate_map,
    has_pending_candidates, schema_compat,
):
    preview_binding_ref = {
        "path": binding_path,
        "schema_version": "newrouge.b-route-binding.v1",
        "entity_id": plan_id,
        "revision": binding_revision,
        "digest": _owner.codec.canonical_digest(binding_preview),
        "verification_mode": "canonical",
        "codec_version": _owner.codec.CODEC_VERSION,
    }
    source_refs = _owner._dedupe_owned_refs(
        [plan["source_identity"]["manifest_ref"], plan["source_identity"]["ledger_ref"]]
    )
    origins_by_tid: dict[int, dict[str, Any]] = {
        row["task_id"]: _owner.copy.deepcopy(row) for row in origins.get("tasks", [])
    }
    origin_tasks = _merge_preview_origin_rows(_owner,
        source_refs, origins_by_tid, removed_existing_tids, mapped_existing_tids, plan_id,
        plan_ref, existing_map, candidate_map, preview_binding_ref,
    )
    origins_preview: dict[str, Any] = {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": int(origins["revision"]) + 1,
        "tasks": origin_tasks,
        "frozen_legacy_refs": _owner.copy.deepcopy(origins.get("frozen_legacy_refs", [])),
    }
    _verify_preview_origins_schema(_owner,
        origins_preview, origin_tasks, has_pending_candidates, schema_compat, plan_id, plan_ref,
    )
    return origins_preview
