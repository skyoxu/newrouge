"""Task preview preview protection input."""

from __future__ import annotations


def _validate_preview_protection_definition(_owner, doc, ref_path):
    definition = doc.get("definition")
    if not isinstance(definition, dict):
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            owning_stage="3C",
            entity_id=ref_path,
            expected="protection-input definition object",
            actual=type(definition).__name__,
            resume_ref=ref_path,
            path=ref_path,
        )
    if (
        definition.get("projection_codec") != _owner.codec.PROJECTION_CODEC
        or definition.get("content_codec") != _owner.codec.CODEC_VERSION
        or definition.get("mutable_allowlist") != ["Task.status", "Task.subtasks[].status"]
    ):
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_CODEC_VERSION,
            owning_stage="3C",
            entity_id=ref_path,
            expected="Story 1.5 exact definition projection",
            actual=definition,
            resume_ref=ref_path,
            path=ref_path,
        )
    if not _owner.protection._same_json(doc.get("authorization"), _owner.protection.AUTHORIZATION):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            owning_stage="3C",
            entity_id=ref_path,
            expected=_owner.protection.AUTHORIZATION,
            actual=doc.get("authorization"),
            resume_ref=ref_path,
            path=ref_path,
        )


def _verify_preview_protection_owned_refs(_owner, doc, obs, ref_path):
    for key in (
        "inventory_ref",
        "snapshot_ref",
        "task_definitions_ref",
        "triplet_definition_ref",
        "raw_archive_index_ref",
        "frozen_a_candidates_ref",
        "historical_inventory_ref",
    ):
        if key in doc:
            _owner.preflight.owned(doc[key], obs)
    if type(doc.get("manifest_refs")) is not list:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            owning_stage="3C",
            entity_id=ref_path,
            expected="manifest_refs array",
            actual=type(doc.get("manifest_refs")).__name__,
            resume_ref=ref_path,
            path=ref_path,
        )
    for reference in doc.get("rules_refs", []):
        if type(reference) is not dict or not {"path", "raw_digest"} <= set(reference):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_REFERENCE,
                owning_stage="3C",
                entity_id=ref_path,
                expected="rule identity with path and raw_digest",
                actual=reference,
                resume_ref=ref_path,
                path=ref_path,
            )
        _owner.preflight._binding({key: reference[key] for key in ("path", "raw_digest")}, obs)
    if type(doc.get("review")) is not dict or "evidence_ref" not in doc["review"]:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            owning_stage="3C",
            entity_id=ref_path,
            expected="external review evidence_ref",
            actual=doc.get("review"),
            resume_ref=ref_path,
            path=ref_path,
        )
    _owner.preflight.owned(doc["review"]["evidence_ref"], obs)
    snap_ref = doc.get("snapshot_ref")
    inv_ref = doc.get("inventory_ref")
    if (
        not isinstance(snap_ref, dict)
        or not isinstance(snap_ref.get("ref"), str)
        or not isinstance(inv_ref, dict)
        or not isinstance(inv_ref.get("files"), list)
        or not inv_ref["files"]
    ):
        _owner._fail(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            owning_stage="3C",
            entity_id=ref_path,
            expected="protection-input snapshot_ref and inventory_ref",
            actual={"snapshot_ref": snap_ref, "inventory_ref": inv_ref},
            resume_ref=ref_path,
            path=ref_path,
        )
    snapshot_path = _owner.preflight.path(snap_ref["ref"].split("#", 1)[0])
    obs.read(snapshot_path)
    return snapshot_path
