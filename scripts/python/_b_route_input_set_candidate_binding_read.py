"""Input set candidate binding read."""

from __future__ import annotations

from typing import Any
import _b_route_input_set_candidate_binding_mappings as _candidate_binding_mappings


def _read_candidate_binding_record(
    _owner,
    observations,
    candidate_binding_path,
    candidate_overlay,
    entity_id,
    committed_plan_refs_by_id,
):
    cand_rel = _owner.preflight.path(candidate_binding_path)
    if candidate_overlay and cand_rel in candidate_overlay:
        cand_raw = candidate_overlay[cand_rel]
    else:
        cand_raw = observations.read(cand_rel)
    checked = _owner.records.validate_record(cand_raw, path=None)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    cand_doc = _owner.codec.strict_json_loads(cand_raw)
    if cand_doc.get("schema_version") != "newrouge.b-route-binding.v1":
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected="newrouge.b-route-binding.v1",
            actual=cand_doc.get("schema_version"),
            resume_ref=cand_rel,
        )
    cand_plan_id = cand_doc["plan_id"]
    if cand_plan_id not in committed_plan_refs_by_id:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected=sorted(committed_plan_refs_by_id),
            actual=cand_plan_id,
            resume_ref=cand_rel,
        )
    expected_plan_ref = committed_plan_refs_by_id[cand_plan_id]
    cand_plan_ref = cand_doc["plan_ref"]
    if _owner.codec.canonical_digest(cand_plan_ref) != _owner.codec.canonical_digest(expected_plan_ref):
        _owner._fail(
            _owner.codec.ReasonCode.REVISION_MISMATCH,
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=entity_id,
            expected=expected_plan_ref,
            actual=cand_plan_ref,
            resume_ref=cand_rel,
        )
    plan_doc = _owner.resolver._load_formal_json(observations, cand_plan_ref)
    if plan_doc.get("plan_id") != cand_plan_id or plan_doc.get("revision") != cand_plan_ref["revision"]:
        _owner._fail(
            _owner.codec.ReasonCode.REVISION_MISMATCH,
            stage=_owner.codec.Stage.REFERENCE,
            entity_id=entity_id,
            expected=[cand_plan_id, cand_plan_ref["revision"]],
            actual=[plan_doc.get("plan_id"), plan_doc.get("revision")],
            resume_ref=cand_rel,
        )
    return cand_rel, cand_raw, cand_doc, cand_plan_id, plan_doc


def _verify_candidate_owned_refs(_owner, observations, candidate_overlay, cand_doc):
    for child in _owner.records._walk(cand_doc):
        if type(child) is dict and set(child) == {"owner", "ref", "files"}:
            if candidate_overlay and any(_owner.preflight.path(f["path"]) in candidate_overlay for f in child["files"]):
                def _rb_cand(rel_p: str) -> bytes:
                    norm = _owner.preflight.path(rel_p)
                    if norm in candidate_overlay:
                        return candidate_overlay[norm]
                    return observations.read(norm)

                def _contracts_cand() -> dict[str, bytes]:
                    return _owner.records._Bytes(candidate_overlay, observations.root).contracts()

                _owner.record_owners.resolve_owned_ref(child, read_bytes=_rb_cand, contract_sources=_contracts_cand)
            else:
                _owner.preflight.owned(child, observations)


def _validate_and_load_candidate_binding(
    _owner,
    *,
    observations: preflight.Observations,
    candidate_binding_path: str,
    task_id: int,
    committed_plan_refs_by_id: dict[str, dict[str, Any]],
    loaded_plans: dict[str, dict[str, Any]],
    catalog: dict[str, Any],
    task_join: records.TaskJoinContext,
    candidate_overlay: dict[str, bytes] | None,
) -> tuple[str, bytes, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Strictly validate an explicit uncommitted candidate binding and verify plan_ref + OwnedRefs."""
    entity_id = str(task_id)
    cand_rel, cand_raw, cand_doc, cand_plan_id, plan_doc = _read_candidate_binding_record(_owner,
        observations, candidate_binding_path, candidate_overlay, entity_id, committed_plan_refs_by_id,
    )

    # Verify task_mappings, obligations, implementation_objects, and TaskJoinContext.
    master_tasks, views = task_join.indexes()
    plan_req_ids = {r["requirement_id"] for r in plan_doc["requirements"]}
    verif_by_req = {r["requirement_id"]: r for r in plan_doc["requirement_verification"]}
    catalog_flow_ids = {r["definition_id"] for r in catalog["definition_owners"] if r["kind"] == "flow"}
    obl_by_id = {r["id"]: r for r in cand_doc["obligations"]}
    obl_ids = set(obl_by_id)
    mapped_tids = {m["task_id"] for m in cand_doc["task_mappings"]}

    if task_id not in mapped_tids:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected=f"candidate binding task_mappings containing task_id {task_id}",
            actual=sorted(mapped_tids),
            resume_ref=cand_rel,
        )
    _candidate_binding_mappings._validate_candidate_objects_and_obligations(_owner,
        cand_doc, mapped_tids, catalog_flow_ids, plan_req_ids, entity_id, cand_rel, verif_by_req, cand_plan_id,
    )
    target_mapping = _candidate_binding_mappings._find_candidate_task_mapping(_owner,
        cand_doc, task_id, entity_id, cand_rel, master_tasks, views, plan_req_ids, verif_by_req, obl_ids, catalog_flow_ids, cand_plan_id,
    )
    _verify_candidate_owned_refs(_owner, observations, candidate_overlay, cand_doc)

    cand_ref = {
        "path": cand_rel,
        "schema_version": "newrouge.b-route-binding.v1",
        "entity_id": cand_plan_id,
        "revision": cand_doc["binding_revision"],
        "digest": _owner.codec.raw_digest(cand_raw),
        "verification_mode": "raw",
        "codec_version": None,
    }
    return cand_rel, cand_raw, cand_ref, cand_doc, target_mapping
