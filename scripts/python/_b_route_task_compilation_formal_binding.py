"""Task compilation formal binding."""

from __future__ import annotations

from typing import Any


def _materialize_compilation_binding(_owner, preview_doc, binding_revision, plan_ref, plan_id, allocated):
    binding = _owner.deepcopy(preview_doc["binding_preview"])
    binding["binding_revision"] = binding_revision
    binding["plan_ref"] = _owner.deepcopy(plan_ref)
    binding["stage"] = "3C"

    for row in binding["task_mappings"]:
        if row["task_id"] is None:
            ckey = row.pop("candidate_key")
            alloc = allocated[ckey]
            row["task_id"] = alloc["taskmaster_id"]
            row["view_refs"] = [
                {"view": vref["view"], "business_id": alloc["business_id"]}
                for vref in row["view_refs"]
            ]
        else:
            row.pop("candidate_key", None)
    binding["task_mappings"].sort(key=lambda item: item["task_id"])

    for obj in binding["implementation_objects"]:
        ckeys = obj.pop("responsible_candidate_keys", [])
        tids = set(obj.get("responsible_task_ids", []))
        for ckey in ckeys:
            tids.add(allocated[ckey]["taskmaster_id"])
        obj["responsible_task_ids"] = sorted(tids)

    binding_path = f"{_owner.records.BASE}bindings/{plan_id}/{binding_revision}.json"
    checked = _owner.records.validate_record(binding, path=binding_path)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    binding_raw = _owner.projection.serialized(binding)
    binding_ref = _owner.projection.reference(binding_path, binding_raw)
    return binding, binding_path, binding_ref


def _compile_binding_and_origins(
    _owner, *, preview_doc: dict[str, Any], allocated: dict[str, dict[str, Any]],
    current_origins: dict[str, Any], plan_id: str, plan_ref: dict[str, Any],
    binding_revision: int,
) -> tuple[dict[str, Any], str, dict[str, Any], dict[str, Any]]:
    """Materialize formal newrouge.b-route-binding.v1 and newrouge.b-route-origins.v1."""
    binding, binding_path, binding_ref = _materialize_compilation_binding(_owner,
        preview_doc, binding_revision, plan_ref, plan_id, allocated,
    )

    # Merge origins against live committed origins without losing other plans or frozen_legacy_refs.
    origins_by_tid: dict[int, dict[str, Any]] = {
        row["task_id"]: _owner.deepcopy(row) for row in current_origins.get("tasks", [])
    }
    preview_origins_by_tid: dict[int, dict[str, Any]] = {}
    for row in preview_doc["origins_preview"]["tasks"]:
        if row["task_id"] is None:
            ckey = row["candidate_key"]
            tid = allocated[ckey]["taskmaster_id"]
        else:
            tid = row["task_id"]
        preview_origins_by_tid[tid] = _owner.deepcopy(row)

    mapped_tids = {row["task_id"] for row in binding["task_mappings"]}
    # Remove this plan from any task previously mapped to this plan that is no longer mapped (retire/split/merge).
    for tid in list(origins_by_tid):
        if tid in mapped_tids:
            continue
        row = origins_by_tid[tid]
        had_this_plan = any(p["entity_id"] == plan_id for p in row["plan_refs"]) or any(
            b["entity_id"] == plan_id for b in row["binding_refs"]
        )
        if not had_this_plan:
            continue
        rem_plans = [p for p in row["plan_refs"] if p["entity_id"] != plan_id]
        rem_bindings = [b for b in row["binding_refs"] if b["entity_id"] != plan_id]
        if not rem_plans:
            del origins_by_tid[tid]
        else:
            row["plan_refs"] = rem_plans
            row["binding_refs"] = rem_bindings

    for tid in sorted(mapped_tids):
        src_row = preview_origins_by_tid.get(tid)
        source_refs = _owner.deepcopy(src_row["source_refs"]) if src_row is not None else []
        existing = origins_by_tid.get(tid)
        if existing is None:
            origins_by_tid[tid] = {
                "task_id": tid,
                "source_refs": _owner._dedupe_owned_refs(source_refs),
                "plan_refs": [_owner.deepcopy(plan_ref)],
                "binding_refs": [_owner.deepcopy(binding_ref)],
            }
        else:
            existing["source_refs"] = _owner._dedupe_owned_refs(existing["source_refs"] + source_refs)
            existing["plan_refs"] = [p for p in existing["plan_refs"] if p["entity_id"] != plan_id] + [
                _owner.deepcopy(plan_ref)
            ]
            existing["binding_refs"] = [b for b in existing["binding_refs"] if b["entity_id"] != plan_id] + [
                _owner.deepcopy(binding_ref)
            ]

    origins = {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": int(current_origins["revision"]) + 1,
        "tasks": [origins_by_tid[tid] for tid in sorted(origins_by_tid)],
        "frozen_legacy_refs": _owner.deepcopy(current_origins.get("frozen_legacy_refs", [])),
    }
    origins_path = _owner.records.BASE + "task-origins.v1.json"
    origins_check = _owner.records.validate_record(origins, path=origins_path)
    if not origins_check.ok:
        raise _owner.codec.CodecError(origins_check.diagnostic)
    return binding, binding_path, binding_ref, origins


def _collect_plan_authority_files(_owner, snapshot: CompilationSnapshot, plan: dict[str, Any]) -> None:
    for child in _owner.records._walk(plan):
        if set(child) == {"owner", "ref", "files"}:
            for item in child["files"]:
                raw = snapshot.read(item["path"])
                _owner._require(
                    _owner.codec.raw_digest(raw) == item["raw_digest"],
                    item["raw_digest"],
                    item["path"],
                    _owner.codec.ReasonCode.INPUT_STALE,
                )
