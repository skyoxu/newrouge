"""Input set b route plan inputs."""

from __future__ import annotations

from typing import Any


def _observe_input_plan_records(_owner, all_plan_refs, observations, items, sealed_digests, sealed_log_paths, entity_id):
    loaded_plans: dict[str, tuple[dict[str, Any], bytes, dict[str, Any]]] = {}
    for pid in sorted(all_plan_refs):
        pref = all_plan_refs[pid]
        praw = observations.read(pref["path"])
        pdoc = _owner.resolver._load_formal_json(observations, pref)
        loaded_plans[pid] = (pref, praw, pdoc)
        items[("plan", f"plan:{pid}")] = _owner._make_item(
            category="plan",
            locator=f"plan:{pid}",
            raw_digest=_owner.codec.raw_digest(praw),
            normalization_mode="canonical_json",
            codec_version=_owner.codec.CODEC_VERSION,
            normalized_digest=_owner.codec.canonical_digest(pdoc),
            return_stage="3B",
            details={"path": pref["path"], "plan_id": pid, "revision": pdoc["revision"]},
        )
        # Source identity (manifest_ref + ledger_ref + source_revision/source_manifest_digest).
        src_id = pdoc["source_identity"]
        _owner._observe_owned_ref_items(
            src_id["manifest_ref"],
            observations=observations,
            sealed_digests=sealed_digests,
            allow_sealed_logs=True,
            category="source_manifest",
            return_stage="3A",
            committed=True,
            items=items,
            sealed_log_paths=sealed_log_paths,
            entity_id=entity_id,
        )
        _owner._observe_owned_ref_items(
            src_id["ledger_ref"],
            observations=observations,
            sealed_digests=sealed_digests,
            allow_sealed_logs=True,
            category="source_ledger",
            return_stage="3A",
            committed=True,
            items=items,
            sealed_log_paths=sealed_log_paths,
            entity_id=entity_id,
        )
        src_meta = {
            "plan_id": pid,
            "source_revision": src_id["source_revision"],
            "source_manifest_digest": src_id["source_manifest_digest"],
        }
        items[("source_identity", f"source_identity:{pid}")] = _owner._make_item(
            category="source_identity",
            locator=f"source_identity:{pid}",
            raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(src_meta)),
            normalization_mode="canonical_json",
            codec_version=_owner.codec.CODEC_VERSION,
            normalized_digest=_owner.codec.canonical_digest(src_meta),
            return_stage="3A",
            details=src_meta,
        )
        # Harvest plan adoption_proof_refs (clean-clone logs/ sealed by ancestor 3B receipts).
        for proof_ref in pdoc.get("adoption_proof_refs", []):
            _owner._observe_owned_ref_items(
                proof_ref,
                observations=observations,
                sealed_digests=sealed_digests,
                allow_sealed_logs=True,
                category="adoption_proof",
                return_stage="3B",
                committed=True,
                items=items,
                sealed_log_paths=sealed_log_paths,
                entity_id=entity_id,
            )
    return loaded_plans


def _observe_origin_source_refs(_owner, origin, observations, sealed_digests, items, sealed_log_paths, entity_id):
    for sref in origin["source_refs"]:
        _owner._observe_owned_ref_items(
            sref,
            observations=observations,
            sealed_digests=sealed_digests,
            allow_sealed_logs=True,
            category="source",
            return_stage="3A",
            committed=True,
            items=items,
            sealed_log_paths=sealed_log_paths,
            entity_id=entity_id,
        )


def _record_input_origin_and_definition_items(
    _owner,
    origins,
    origins_raw,
    task_id,
    entity_id,
    uses_cand,
    cand_doc_active,
    cand_ref_active,
    effective_bindings,
    items,
    origin,
    effective_resolved_definitions,
):
    origins_row = next((r for r in origins["tasks"] if r["task_id"] == task_id), None)
    if origins_row is None:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="task_id entry in task-origins.v1.json",
            actual=task_id,
            resume_ref=_owner.resolver.ORIGINS_PATH,
        )
    if uses_cand and cand_doc_active is not None and cand_ref_active is not None:
        slice_binding_refs = [
            cand_ref_active if bref["entity_id"] == cand_doc_active["plan_id"] else bref
            for bref in origins_row["binding_refs"]
        ]
    else:
        slice_binding_refs = list(origins_row["binding_refs"])
    origins_slice = {
        "task_id": task_id,
        "source_refs": sorted(origins_row["source_refs"], key=_owner.resolver._owned_ref_sort_key),
        "plan_refs": sorted(origins_row["plan_refs"], key=_owner.resolver._plan_ref_sort_key),
        "binding_refs": sorted(slice_binding_refs, key=_owner.resolver._plan_ref_sort_key),
    }
    binding_stages = [
        bdoc["stage"]
        for (_bref, _braw, bdoc, _mapping, _comm) in effective_bindings.values()
        if bdoc["stage"] in _owner.STAGE_RANK
    ]
    origins_stage = max(binding_stages, key=lambda s: _owner.STAGE_RANK[s]) if binding_stages else "3C"
    items[("task_origins", f"task_origins:task:{task_id}")] = _owner._make_item(
        category="task_origins",
        locator=f"task_origins:task:{task_id}",
        raw_digest=_owner.codec.raw_digest(origins_raw),
        normalization_mode="task_origins_slice",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=_owner.codec.canonical_digest(origins_slice),
        return_stage=origins_stage,
        committed=(not uses_cand),
        details={"path": _owner.resolver.ORIGINS_PATH, "task_id": task_id, "stage": origins_stage},
    )

    # Recursive resolved_definitions item (return_stage="3B").
    resolved_defs_committed = (not uses_cand) or (
        effective_resolved_definitions == origin["resolved_definitions"]
    )
    items[("resolved_definitions", f"resolved_definitions:task:{task_id}")] = _owner._make_item(
        category="resolved_definitions",
        locator=f"resolved_definitions:task:{task_id}",
        raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(effective_resolved_definitions)),
        normalization_mode="canonical_json",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=_owner.codec.canonical_digest(effective_resolved_definitions),
        return_stage="3B",
        committed=resolved_defs_committed,
        details={"count": len(effective_resolved_definitions)},
    )
