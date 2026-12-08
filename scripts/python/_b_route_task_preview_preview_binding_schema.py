"""Task preview preview binding schema."""

from __future__ import annotations

from typing import Any


def _build_preview_binding_document(
    _owner, existing_binding, manifest_info, other_verification_refs, plan_id, binding_revision,
    plan_ref, task_mappings, parts, impl_objects, obligations,
):
    manifest_refs: list[dict[str, Any]] = []
    if existing_binding:
        manifest_refs.extend(existing_binding.get("manifest_refs", []))
    if manifest_info is not None:
        manifest_refs.append(manifest_info["owned_ref"])
    manifest_refs = _owner._dedupe_owned_refs(manifest_refs)

    all_other_refs = list(other_verification_refs)
    if existing_binding:
        all_other_refs.extend(existing_binding.get("other_verification_refs", []))
    all_other_refs = _owner._dedupe_owned_refs(all_other_refs)

    binding_preview: dict[str, Any] = {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": plan_id,
        "binding_revision": binding_revision,
        "plan_ref": _owner.copy.deepcopy(plan_ref),
        "stage": "3C",
        "task_mappings": task_mappings,
        "parts": parts,
        "implementation_objects": impl_objects,
        "obligations": obligations,
        "manifest_refs": manifest_refs,
        "other_verification_refs": all_other_refs,
    }
    return binding_preview


def _verify_preview_binding_schema(_owner, plan_id, binding_revision, plan_ref, task_mappings, binding_preview):
    binding_path = f"{_owner.records.BASE}bindings/{plan_id}/{binding_revision}.json"
    has_pending_candidates = any(m["task_id"] is None for m in task_mappings)
    if not has_pending_candidates:
        validation = _owner.records.validate_record(binding_preview, path=binding_path)
    else:
        scratch = _owner.copy.deepcopy(binding_preview)
        next_temp_id = max([m["task_id"] for m in task_mappings if m["task_id"] is not None] or [0]) + 100000
        ckey_to_temp: dict[str, int] = {}
        for m in scratch["task_mappings"]:
            if m["task_id"] is None:
                ckey = m.pop("candidate_key")
                ckey_to_temp[ckey] = next_temp_id
                m["task_id"] = next_temp_id
                next_temp_id += 1
        for obj in scratch["implementation_objects"]:
            ckeys = obj.pop("responsible_candidate_keys", [])
            for ck in ckeys:
                if ck in ckey_to_temp and ckey_to_temp[ck] not in obj["responsible_task_ids"]:
                    obj["responsible_task_ids"].append(ckey_to_temp[ck])
            obj["responsible_task_ids"] = sorted(set(obj["responsible_task_ids"]))
        validation = _owner.records.validate_record(scratch, path=binding_path)

    schema_compat = {
        "binding_schema": "newrouge.b-route-binding.v1",
        "origins_schema": "newrouge.b-route-origins.v1",
        "binding_isomorphic_valid": validation.ok,
        "has_pending_candidate_keys": has_pending_candidates,
        "binding_validation_diagnostic": None if validation.ok else validation.diagnostic.to_dict(),
    }
    if not validation.ok:
        _owner._fail(
            validation.diagnostic.reason_code,
            owning_stage="3C",
            stage=validation.diagnostic.stage or _owner.codec.Stage.SCHEMA,
            entity_id=plan_id,
            expected="binding_preview isomorphic to newrouge.b-route-binding.v1",
            actual=validation.diagnostic.to_dict(),
            resume_ref=plan_ref["path"],
            path=binding_path,
        )
    return binding_path, has_pending_candidates, schema_compat
